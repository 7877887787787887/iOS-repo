"""Build EDID and the matching DRM mode for the J72t virtual panel only."""
from pathlib import Path
import sys

WIDTH, HEIGHT = 1536, 2048
MM_X, MM_Y = 148, 197  # Orchard adbe_panels_s8000
HBLANK, VBLANK = 64, 32
CLOCK = (WIDTH + HBLANK) * (HEIGHT + VBLANK) * 60 // 1000


def edid():
    # Synthetic VMM monitor. Blanking is a virtual timing, not a panel dump.
    block = bytearray(128)
    block[:8] = b"\0" + b"\xff"*6 + b"\0"
    block[8:10] = ((22 << 10) | (13 << 5) | 13).to_bytes(2, "big")
    block[10:12] = (0x72).to_bytes(2, "little")
    block[16:25] = bytes((1, 34, 1, 4, 0xa0, 15, 20, 120, 0x06))
    block[25:35] = bytes.fromhex("ee 91 a3 54 4c 99 26 0f 50 54")
    block[38:54] = b"\x01\x01"*8
    def pair(a, b):
        return bytes((a & 255, b & 255, (a >> 8 << 4) | (b >> 8)))
    block[54:72] = ((CLOCK // 10).to_bytes(2, "little") +
                    pair(WIDTH, HBLANK) + pair(HEIGHT, VBLANK) +
                    bytes((16, 32, 0x48, 0)) + pair(MM_X, MM_Y) + bytes((0, 0, 0x1e)))
    block[72:90] = b"\0\0\0\xfc\0J72t Virtual\n"
    block[90:126] = (b"\0\0\0\x10" + bytes(14))*2
    block[127] = -sum(block) & 255
    return bytes(block)


def patch(path):
    source = path.read_text()
    def change(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("Unexpected VKMS source: " + old)
        source = source.replace(old, new)
    change("drm_connector_helper_add(&connector->base, &vkms_conn_helper_funcs);",
           """drm_connector_attach_edid_property(&connector->base);
    ret = drm_connector_set_panel_orientation(&connector->base, DRM_MODE_PANEL_ORIENTATION_NORMAL);
    if (ret)
        return ERR_PTR(ret);
    drm_connector_helper_add(&connector->base, &vkms_conn_helper_funcs);""")
    raw = ",\n        ".join(", ".join(f"0x{x:02x}" for x in edid()[i:i+8]) for i in range(0, 128, 8))
    change("DRM_MODE_INIT(60, 1536, 2048, DRM_MODE_RES_MM(1536, 96ul), DRM_MODE_RES_MM(2048, 96ul))",
           f"""DRM_MODE("1536x2048", DRM_MODE_TYPE_DRIVER, {CLOCK},
                 {WIDTH}, {WIDTH+16}, {WIDTH+48}, {WIDTH+HBLANK}, 0,
                 {HEIGHT}, {HEIGHT+4}, {HEIGHT+12}, {HEIGHT+VBLANK}, 0,
                 DRM_MODE_FLAG_PHSYNC | DRM_MODE_FLAG_PVSYNC),
        .width_mm = {MM_X}, .height_mm = {MM_Y}""")
    change("mode = drm_mode_duplicate(connector->dev, &panel);",
           f"""static const u8 panel_edid[] = {{
        {raw}
    }};
    const struct drm_edid *edid = drm_edid_alloc(panel_edid, sizeof(panel_edid));
    int ret;
    if (!edid)
        return 0;
    ret = drm_edid_connector_update(connector, edid);
    drm_edid_free(edid);
    if (ret) {{
        pr_err("J72VM panel metadata error %d\\n", ret);
        return 0;
    }}
    connector->display_info.width_mm = panel.width_mm;
    connector->display_info.height_mm = panel.height_mm;
    pr_info_once("J72VM panel EDID %ux%u mm normal %u Hz\\n",
                  panel.width_mm, panel.height_mm, drm_mode_vrefresh(&panel));
    mode = drm_mode_duplicate(connector->dev, &panel);""")
    path.write_text(source)
    path = path.with_name("vkms_plane.c")
    source = path.read_text()
    change("drm_plane_helper_add(&plane->base, &vkms_plane_helper_funcs);",
           """if (drm_plane_create_blend_mode_property(&plane->base, BIT(DRM_MODE_BLEND_PREMULTI)))
        return ERR_PTR(-ENOMEM);
    drm_plane_helper_add(&plane->base, &vkms_plane_helper_funcs);""")
    change("ret = drm_gem_plane_helper_prepare_fb(plane, state);",
           r"""ret = drm_gem_plane_helper_prepare_fb(plane, state);
    if (!ret && fb->width == 1536 && fb->height == 2048 &&
        fb->format->format == DRM_FORMAT_ARGB8888 && __kuid_val(current_uid()) == 1000)
        pr_info_once("J72VM H4 AR24 prepared uid=1000 pid=%d end\n", current->tgid);""")
    path.write_text(source)


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
