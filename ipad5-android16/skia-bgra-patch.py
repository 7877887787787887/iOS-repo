"""Apply the narrowly scoped J72t Skia external-buffer format mapping."""

ANCHOR = 'case AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM:'
BGRA_CASE = 'case AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM:'


def apply(source):
    if source.count(ANCHOR) != 1 or BGRA_CASE in source:
        raise ValueError('Unexpected Skia hardware buffer format table')
    return '#include <vndk/hardware_buffer.h>\n' + source.replace(ANCHOR, '''
        case AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM:
            return GrBackendFormats::MakeGL(GR_GL_BGRA8, GR_GL_TEXTURE_EXTERNAL);
        ''' + ANCHOR)
