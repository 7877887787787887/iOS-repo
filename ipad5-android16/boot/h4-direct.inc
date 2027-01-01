// ARM64 experiment for a disposable J72t VM. The supported layout has
// one opaque app and two premultiplied bars, all at their native scale.
#include <arm_neon.h>
#include <linux/dma-buf.h>
#include <sync/sync.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/system_properties.h>
#include <xf86drm.h>

namespace android {
namespace h4 {
constexpr unsigned kW = 1536, kH = 2048, kStride = kW * 4;

struct Mapping {
  uint8_t *ptr = nullptr;
  size_t bytes = 0;
  int fd = -1;
  uint64_t active = 0;
  Mapping() = default;
  Mapping(const Mapping&) = delete;
  Mapping& operator=(const Mapping&) = delete;

  bool Map(int handle, size_t length, bool write) {
    struct stat info{};
    if (handle < 0 || fstat(handle, &info) || info.st_size < static_cast<off_t>(length))
      return false;
    void *p = mmap(nullptr, length, write ? PROT_WRITE : PROT_READ, MAP_SHARED, handle, 0);
    if (p == MAP_FAILED) return false;
    ptr = static_cast<uint8_t*>(p);
    bytes = length;
    fd = handle;
    return true;
  }
  bool Sync(uint64_t flags) {
    dma_buf_sync arg{flags};
    return TEMP_FAILURE_RETRY(ioctl(fd, DMA_BUF_IOCTL_SYNC, &arg)) == 0;
  }
  bool Begin(uint64_t mode) {
    if (active || !Sync(mode | DMA_BUF_SYNC_START)) return false;
    active = mode;
    return true;
  }
  bool End() {
    if (!active) return true;
    const bool ok = Sync(active | DMA_BUF_SYNC_END);
    active = 0;
    return ok;
  }
  ~Mapping() {
    End();
    if (ptr) munmap(ptr, bytes);
  }
};

struct Target {
  SharedFd dma;
  LayerData layer{};
  Mapping output;
  bool Allocate(DrmDevice& drm) {
    const int fd = *drm.GetFd();
    drm_mode_create_dumb request{};
    request.width = kW;
    request.height = kH;
    request.bpp = 32;
    if (drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &request)) return false;
    int prime = -1;
    if (request.pitch != kStride || request.size < kStride * kH ||
        drmPrimeHandleToFD(fd, request.handle, DRM_CLOEXEC | DRM_RDWR, &prime)) {
      drm_mode_destroy_dumb destroy{};
      destroy.handle = request.handle;
      drmIoctl(fd, DRM_IOCTL_MODE_DESTROY_DUMB, &destroy);
      return false;
    }
    dma = MakeSharedFd(prime);
    BufferInfo bi{};
    bi.width = kW;
    bi.height = kH;
    bi.pitches[0] = kStride;
    bi.sizes[0] = kStride * kH;
    bi.format = DRM_FORMAT_ARGB8888;
    bi.prime_fds[0] = prime;
    bi.blend_mode = BufferBlendMode::kNone;
    // DrmFbIdHandle assumes ownership of the new GEM handle.
    layer.fb = DrmFbIdHandle::CreateInstance(&bi, request.handle, drm);
    layer.bi = bi;
    return layer.fb && output.Map(prime, kStride * kH, true);
  }
};

// v = premultiplied foreground + background * (255 - alpha) / 255.
// Round the division to nearest. Saturate malformed premultiplied values.
inline uint8x16_t Over(uint8x16_t fg, uint8x16_t bg, uint8x16_t inverse) {
  auto scale = [](uint8x8_t x, uint8x8_t y) {
    auto p = vmull_u8(x, y);
    auto bias = vaddq_u16(p, vdupq_n_u16(128));
    return vshrn_n_u16(vsraq_n_u16(bias, bias, 8), 8);
  };
  return vqaddq_u8(fg, vcombine_u8(scale(vget_low_u8(bg), vget_low_u8(inverse)),
                                  scale(vget_high_u8(bg), vget_high_u8(inverse))));
}

inline void Paint(uint8_t *out, const uint8_t *app, const uint8_t *bar, unsigned rows) {
  for (unsigned i = 0; i < rows * kStride; i += 64) {
    auto pixel = vld4q_u8(app + i);
    if (bar) {
      auto top = vld4q_u8(bar + i);
      auto inverse = vmvnq_u8(top.val[3]);
      for (unsigned c = 0; c < 3; ++c)
        pixel.val[c] = Over(top.val[c], pixel.val[c], inverse);
    }
    std::swap(pixel.val[0], pixel.val[2]);
    pixel.val[3] = vdupq_n_u8(255);
    vst4q_u8(out + i, pixel);
  }
}

inline bool Layout(HwcLayer& layer, unsigned z, unsigned y, unsigned height) {
  const auto *b = layer.TraceBuffer();
  const auto& pi = layer.GetLayerData().pi;
  if (layer.GetSfType() != HWC2::Composition::Device || layer.GetZOrder() != z ||
      !b || b->width != kW || b->height != height || b->pitches[0] != kStride ||
      b->modifiers[0] || b->offsets[0] || b->prime_fds[0] < 0 ||
      b->format != (z ? DRM_FORMAT_ABGR8888 : DRM_FORMAT_XBGR8888) ||
      layer.TraceBlend() != (z ? BufferBlendMode::kPreMult : BufferBlendMode::kNone) ||
      pi.alpha != 1.f || pi.transform.hflip || pi.transform.vflip || pi.transform.rotate90 ||
      !pi.display_frame.i_rect) return false;
  const auto& d = *pi.display_frame.i_rect;
  if (d.left || d.right != int(kW) || d.top != int(y) || d.bottom != int(y + height))
    return false;
  if (!pi.source_crop.f_rect) return true;
  const auto& s = *pi.source_crop.f_rect;
  return !s.left && !s.top && s.right == float(kW) && s.bottom == float(height);
}
}  // namespace h4

struct H4Direct {
  std::array<h4::Target, 3> targets{};
  bool disabled = false;

  std::shared_ptr<LayerData> Compose(DrmDevice& drm, const std::vector<HwcLayer*>& layers) {
    if (disabled || layers.size() != 3 || !h4::Layout(*layers[0], 0, 0, 2048) ||
        !h4::Layout(*layers[1], 1, 0, 48) || !h4::Layout(*layers[2], 2, 1814, 234))
      return {};
    char gpu[PROP_VALUE_MAX]{};
    __system_property_get("ro.hardware.vulkan", gpu);
    if (strcmp(gpu, "pastel") != 0) return {};
    h4::Target *target = nullptr;
    for (auto& item : targets) {
      // DRM and the active/staged plans hold strong framebuffer references.
      if (item.layer.fb && item.layer.fb.use_count() != 1) continue;
      if (!item.layer.fb && !item.Allocate(drm)) {
        ALOGW("H4 direct target unavailable");
        disabled = true;
        return {};
      }
      target = &item;
      break;
    }
    if (!target) return {};
    h4::Mapping input[3];
    for (unsigned i = 0; i < 3; ++i) {
      const auto& fence = layers[i]->GetLayerData().acquire_fence;
      if (fence && sync_wait(*fence, 0) != 0) return {};
      const auto *b = layers[i]->TraceBuffer();
      if (!input[i].Map(b->prime_fds[0], b->height * h4::kStride, false) ||
          !input[i].Begin(DMA_BUF_SYNC_READ)) {
        ALOGW("H4 direct input unavailable");
        disabled = true;
        return {};
      }
    }
    if (!target->output.Begin(DMA_BUF_SYNC_WRITE)) {
      disabled = true;
      return {};
    }
    auto *out = target->output.ptr;
    const auto *base = input[0].ptr;
    h4::Paint(out, base, input[1].ptr, 48);
    h4::Paint(out + 48*h4::kStride, base + 48*h4::kStride, nullptr, 1766);
    h4::Paint(out + 1814*h4::kStride, base + 1814*h4::kStride, input[2].ptr, 234);
    bool ok = target->output.End();
    for (auto& item : input) ok &= item.End();
    if (!ok) {
      disabled = true;
      return {};
    }
    return std::make_shared<LayerData>(target->layer);
  }
};
}  // namespace android
