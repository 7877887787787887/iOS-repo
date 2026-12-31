// Host-only search for literal log markers in a read-only VM mapping.
// Only candidate offsets cross the API. The existing Python log decoders
// still check each header, process, timestamp, payload and sequence.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <string.h>
#ifdef __aarch64__
#include <arm_neon.h>
#endif

static Py_ssize_t locate(const unsigned char *data, Py_ssize_t start, Py_ssize_t end,
                         const unsigned char *key, Py_ssize_t count)
{
    // The vector at the last key offset must also fit completely.
    Py_ssize_t candidates = end - start - count + 1;
#ifdef __aarch64__
    const uint8x16_t first = vdupq_n_u8(key[0]);
    const uint8x16_t last = vdupq_n_u8(key[count - 1]);
    // Amortize the horizontal reduction and branch over four vectors.
    // Only skip a group if every lane fails the endpoint test.
    while (candidates >= 64) {
        const unsigned char *p = data + start;
        const unsigned char *q = p + count - 1;
        uint8x16_t any = vdupq_n_u8(0);
        for (int i = 0; i < 64; i += 16) {
            uint8x16_t a = vceqq_u8(vld1q_u8(p + i), first);
            uint8x16_t b = vceqq_u8(vld1q_u8(q + i), last);
            any = vorrq_u8(any, vandq_u8(a, b));
        }
        if (vmaxvq_u8(any)) {
            for (int i = 0; i < 64; ++i)
                if (p[i] == key[0] && q[i] == key[count - 1] && !memcmp(p + i, key, count))
                    return start + i;
        }
        start += 64;
        candidates -= 64;
    }
    while (candidates >= 16) {
        const unsigned char *p = data + start;
        uint8x16_t mask = vandq_u8(vceqq_u8(vld1q_u8(p), first),
                                   vceqq_u8(vld1q_u8(p + count - 1), last));
        if (vmaxvq_u8(mask)) {
            for (int lane = 0; lane < 16; ++lane)
                if (mask[lane] && !memcmp(p + lane, key, count))
                    return start + lane;
        }
        start += 16;
        candidates -= 16;
    }
#endif
    for (; candidates > 0; --candidates, ++start)
        if (data[start] == key[0] && !memcmp(data + start, key, count))
            return start;
    return -1;
}

static PyObject *find_marker(PyObject *self, PyObject *args)
{
    Py_buffer data, key;
    Py_ssize_t start, end;
    if (!PyArg_ParseTuple(args, "y*y*nn", &data, &key, &start, &end))
        return NULL;
    PyObject *result = NULL;
    if (!key.len || start < 0 || end < start || end > data.len) {
        PyErr_SetString(PyExc_ValueError, "Expected a nonempty key and a bounded search");
    } else {
        result = PyLong_FromSsize_t(locate(data.buf, start, end, key.buf, key.len));
    }
    PyBuffer_Release(&key);
    PyBuffer_Release(&data);
    return result;
}

static PyMethodDef methods[] = {
    {"find", find_marker, METH_VARARGS, "Return first marker offset in [start, end), or -1."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef definition = {
    PyModuleDef_HEAD_INIT,
    .m_name = "_h4scan",
    .m_size = -1,
    .m_methods = methods
};

PyMODINIT_FUNC PyInit__h4scan(void)
{
    return PyModule_Create(&definition);
}
