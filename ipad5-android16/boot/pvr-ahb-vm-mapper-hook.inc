
/* Test-only entry inserted into a disposable VM ICD. Never ship or install. */
__attribute__((visibility("default")))
int j72_pvr_vm_probe_layout(const native_handle_t *handle, uint32_t fourcc,
                            uint32_t width, uint32_t height, uint64_t pitch);
__attribute__((visibility("default")))
int j72_pvr_vm_probe_layout(const native_handle_t *handle, uint32_t fourcc,
                            uint32_t width, uint32_t height, uint64_t pitch)
{
   return pvr_try_mapper5_layout(handle, fourcc, width, height, pitch) ? 1 : 0;
}
