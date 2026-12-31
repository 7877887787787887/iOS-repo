// Offline Android init domain and service access checks. No kernel policy changes.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sepol/sepol.h>
#include <sepol/policydb/services.h>

#define CHECK(call) do { if ((call) != 0) { fprintf(stderr, "Failed %s\n", #call); exit(1); } } while (0)

static sepol_security_id_t sid(const char *context) {
    sepol_security_id_t id;
    CHECK(sepol_context_to_sid(context, strlen(context) + 1, &id));
    return id;
}

static sepol_security_class_t cls(const char *name) {
    sepol_security_class_t id;
    CHECK(sepol_string_to_security_class(name, &id));
    return id;
}

static void access_check(sepol_security_id_t from, sepol_security_id_t to,
                         const char *kind, const char *permission, int expected) {
    sepol_security_class_t c = cls(kind);
    sepol_access_vector_t bit;
    struct sepol_av_decision decision = {0};
    CHECK(sepol_string_to_av_perm(c, permission, &bit));
    CHECK(sepol_compute_av(from, to, c, bit, &decision));
    if (!bit || !!(decision.allowed & bit) != expected) {
        fprintf(stderr, "Unexpected %s %s decision, SIDs %u -> %u\n", kind, permission, from, to);
        exit(1);
    }
}

int main(int argc, char **argv) {
    if (argc != 5) return 64;
    FILE *fp = fopen(argv[1], "rb");
    if (!fp) return 1;
    CHECK(sepol_set_policydb_from_file(fp));
    CHECK(fclose(fp));
    const char *domains[] = {"u:r:surfaceflinger:s0", "u:r:hal_graphics_allocator_default:s0",
                             "u:r:hal_graphics_composer_default:s0"};
    sepol_security_id_t init = sid("u:r:init:s0"), services[3];
    for (int i = 0; i < 3; ++i) {
        sepol_security_id_t file = sid(argv[i+2]);
        CHECK(sepol_transition_sid(init, file, cls("process"), &services[i]));
        if (services[i] != sid(domains[i])) {
            fprintf(stderr, "Unexpected init transition for %s, expected %s\n", argv[i+2], domains[i]);
            return 2;
        }
        access_check(init, services[i], "process", "transition", 1);
        access_check(init, file, "file", "execute", 1);
        access_check(services[i], file, "file", "entrypoint", 1);
        access_check(services[i], sid("u:object_r:block_device:s0"), "blk_file", "write", 0);
        printf("PASS init via %s -> %s, raw block write denied\n", argv[i+2], domains[i]);
    }
    for (int i = 1; i < 3; ++i) {
        access_check(services[0], services[i], "binder", "call", 1);
        access_check(services[0], services[i], "binder", "transfer", 1);
        access_check(services[i], services[0], "binder", "transfer", 1);
        access_check(services[0], services[i], "fd", "use", 1);
        // IAllocator takes a description and returns NativeHandles.
        // Composer receives client buffers and supplies release fences.
        access_check(services[i], services[0], "fd", "use", i == 2);
        printf("PASS SurfaceFlinger Binder call and transfer with %s, reverse fd use %s\n",
               domains[i], i == 2 ? "allowed" : "denied");
    }
    access_check(services[2], services[1], "fd", "use", 1);
    puts("PASS composer use of allocator file descriptors");
    return 0;
}
