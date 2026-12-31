// H4 libstagefright only. The full source build uses h4-audio-picture-profile.patch.
// The paired MediaCodec::init writes the domain at +0x1e0, also read in
// createMediaMetrics. Only the boolean third parameter changes for audio.
struct H4Codec {
    unsigned char beforeDomain[0x1e0];
    unsigned domain;
};
constexpr unsigned DOMAIN_AUDIO = 2;
extern "C" void updatePictureProfile(H4Codec*, const void*, bool);
#ifdef H4_VIDEO
constexpr unsigned DOMAIN_VIDEO = 1;
extern "C" void configureVideo(H4Codec* codec, const void* format,
                               const void* surface, unsigned flags) {
    const bool byteBuffer = codec->domain == DOMAIN_VIDEO && !surface && flags == 0;
    updatePictureProfile(codec, format, codec->domain != DOMAIN_AUDIO && !byteBuffer);
}
#else
extern "C" void configureProfile(H4Codec* codec, const void* format) {
    updatePictureProfile(codec, format, codec->domain != DOMAIN_AUDIO);
}
#endif
