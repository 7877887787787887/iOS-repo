"""Generate a private ARM64 driver build from the reviewed Android 16 compiler record."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shlex
import sys
import re
import subprocess


def check(value, reason):
    if not value:
        raise ValueError(reason)


def verified(file, pin):
    data = file.read_bytes()
    check(hashlib.sha256(data).hexdigest() == pin, "Unexpected input " + file.name)
    return data.decode()


def write(file, data):
    if not file.exists() or file.read_bytes() != data.encode():
        file.write_text(data)


def headers(out):
    tree = Path("external/swiftshader")
    gen = out / "soong/.intermediates/external/swiftshader"
    h = gen / "src/commit_header/gen"
    h.mkdir(parents=True, exist_ok=True)
    tools = tree / "third_party/SPIRV-Tools"
    includes = tools.parent / "SPIRV-Headers/include/spirv"
    build = verified(tools / "Android.bp", "49d1d5378a61edf957039d1ffa9e43e37c8fd87f7b93779bf832bf04d44f6d25")

    def invoke(script, *args):
        subprocess.run([sys.executable, "-B", script, *args], check=True)

    invoke(tree / "src/commit_id.py", "gen", h / "commit.h")
    for task in ("generate_grammar_tables", "generate_registry_tables", "update_build_version"):
        dst = gen / "third_party/SPIRV-Tools" / ("swiftshader_spvtools_" + task) / "gen"
        dst.mkdir(parents=True, exist_ok=True)
        tool = tools / "utils" / (task + ".py")
        if task == "generate_grammar_tables":
            for options in re.findall(r'"\$\(location\) (--[^";]*);', build):
                options = options.replace("$(location :swiftshader_spirv_headers_unified1_", str(includes / "unified1") + "/")
                options = options.replace("$(location ", str(dst) + "/").replace(")", "")
                invoke(tool, *shlex.split(options))
            check((dst / "core.insts-unified1.inc").exists(), "Missing grammar")
        elif task == "generate_registry_tables":
            invoke(tool, "--xml=" + str(includes / "spir-v.xml"), "--generator-output=" + str(dst / "generators.inc"))
        else:
            invoke(tool, tools / "CHANGES", dst / "build-version.inc")


def driver_sources(out, all_queues):
    # The device already allocates, constructs, idles and destroys each requested
    # queue separately. Restrict the experiment to the reviewed implementation.
    vk = Path("external/swiftshader/src/Vulkan")
    verified(vk / "VkDevice.cpp", "117db092e552d8b5b473391f442ab4956b34c0c96f3fd866be20e360fbf687d8")
    verified(vk / "VkQueue.cpp", "b4996746429712447bf68c203b9cfc9b4699dd960ef24bb137ce14cb221e5e40")
    code = verified(vk / "VkPhysicalDevice.cpp", "71e5e66d644b500a03dbb904aa59d699849ab2e2a6f3b7940ff60baa613326f7")
    check(code.count("properties.queueCount = 1;") == 1, "Unexpected queue family")
    # Keep ANGLE on its working single queue. HWUI requests two queues on
    # its own instance. Copy only a boolean, never retain the caller's pointers.
    header = verified(vk / "VkPhysicalDevice.hpp", "43d076adde8c32599ba2f0867308c410a7f34336069c222ed582eb638b5663ae")
    check(header.count("private:") == 1, "Unexpected device layout")
    write(out / "VkPhysicalDevice.hpp", header.replace("private:", "private:\n\tbool frameworkQueues = false;"))
    overlay = {"version": 0, "roots": [{"type": "file", "name": str((vk / "VkPhysicalDevice.hpp").resolve()),
                                        "external-contents": str(out / "VkPhysicalDevice.hpp")}]}
    write(out / "overlay.json", json.dumps(overlay))
    ctor = "PhysicalDevice::PhysicalDevice(const void *, void *mem)\n{\n}"
    check(code.count(ctor) == 1, "Unexpected SwiftShader constructor")
    code = code.replace(ctor, """PhysicalDevice::PhysicalDevice(const void *info, void *mem)
{
    const auto *create = static_cast<const VkInstanceCreateInfo *>(info);
    const auto *app = create ? create->pApplicationInfo : nullptr;
    frameworkQueues = app && app->pEngineName && app->pApplicationName &&
        std::strcmp(app->pEngineName, "android framework") == 0 &&
        std::strcmp(app->pApplicationName, "android framework") == 0;
}""")
    count = "2" if all_queues else "frameworkQueues ? 2 : 1"
    write(out / "VkPhysicalDevice.cpp", code.replace("properties.queueCount = 1;",
                                                    f"properties.queueCount = {count};"))
    # A second queue must be able to acquire the semaphore mutex to
    # signal the internal event. Marl events have their own wait lock.
    semaphore = verified(vk / "VkSemaphore.cpp", "8998ea34274a7ca4e8b5ea612aa6785ffb30171cda08d5eafaedb1827e3b7a3c")
    check(semaphore.count("internal.wait();") == 1, "Unexpected binary semaphore wait")
    write(out / "VkSemaphore.cpp", semaphore.replace("internal.wait();",
          "lock.unlock_no_tsa();\n\t\tinternal.wait();\n\t\tlock.lock_no_tsa();"))
    name = "VkDeviceMemoryExternalAndroid.cpp"
    code = verified(vk / name, "2b4ff83bc9aed8aa5e6b8b06e6587df23746de309cdcca5a12c4c05497eedcba")
    for old, new in (
        ("case VK_FORMAT_R8G8B8A8_UNORM:", "case VK_FORMAT_B8G8R8A8_UNORM:\n\t\treturn HAL_PIXEL_FORMAT_BGRA_8888;"),
        ("case AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM:", "case HAL_PIXEL_FORMAT_BGRA_8888:\n\t\treturn VK_FORMAT_B8G8R8A8_UNORM;"),
    ):
        code = code.replace(old, new + "\n\t" + old)
    write(out / name, "#include <system/graphics.h>\n" + code)
    verified(out / name, "c3244ca7d529ea7fe7f1e7a29aa8019d6f5c0abbb80fb4b2cf89716a81e72cc5")


def sf_config(cfg, workers):
    check(workers in (1, 2), "Expected a one- or two-worker compositor")
    count = "cfg.setWorkerThreadCount(threadCount);"
    init = "cfg.setWorkerThreadInitializer([](int) {"
    check(cfg.count(count) == cfg.count(init) == 1, "Unexpected scheduler initialization")
    # Limit the comparison to the default configuration on the dual-core
    # guest. Application processes keep the unmodified pool and affinity.
    select = """
    const char *name = getprogname();
    const bool compositor = config.threadCount == 0 && threadCount == 2 &&
        name && std::strcmp(name, "surfaceflinger") == 0;
    cfg.setWorkerThreadCount(compositor ? %d : threadCount);""" % workers
    identify = """
    cfg.setWorkerThreadInitializer([compositor](int) {
        if(compositor)
            pthread_setname_np(pthread_self(), "J72tSFRender");"""
    includes = "#include <cstdlib>\n#include <cstring>\n#include <pthread.h>\n"
    return includes + cfg.replace(count, select).replace(init, identify)


def time_sources(out, *, ui=False):
    prefix = verified(Path(__file__).with_name("h4-driver-time.inc"),
                      "da66467f70637e9aea0c4fe0331448bf179de504c919817429c8be2f6a5aa4b0")
    probes = {
        "Reactor/LLVMJIT.cpp": ("e0b7f58cc4a9b387bcc34bef7d9f1dd457b4505d7b8a0e37cd097934fabe1691",
                               {"JITBuilder::runPasses": "opt", "JITBuilder::acquireRoutine": "jit"}),
        "Vulkan/VkQueue.cpp": ("b4996746429712447bf68c203b9cfc9b4699dd960ef24bb137ce14cb221e5e40",
                              {"Queue::submitQueue": "execute", "Queue::waitIdle": "idle"}),
        "Vulkan/libVulkan.cpp": ("abf64d68157093763f9daa2b5a4d0ba2a2baea122bbdffd2dfa08ad8fe131520",
                                {"VKAPI_CALL vkQueueSignalReleaseImageANDROID": "release",
                                 "VKAPI_CALL vkCreateGraphicsPipelines": "pipeline",
                                 "VKAPI_CALL vkWaitForFences": "fence"}),
        "Device/Renderer.cpp": ("4a9cef99d283ad4763b4bf1bbf530b57d8d2b39609098d2ddcf32b2276ab8183",
                               {"Renderer::synchronize": "sync", "Renderer::draw": "draw"}),
    }
    if ui:
        prefix = verified(Path(__file__).with_name("h4-systemui-time.inc"),
                          "c139e571cecb7bfdddbf005ef83462517b7c40bfa55c86ecd31b0d1056d96d8a")
        probes["Vulkan/libVulkan.cpp"][1].update({
            "VKAPI_CALL vkAcquireImageANDROID": "acquire", "VKAPI_CALL vkQueueSubmit": "submit"})
        probes.update({
            "Device/PixelProcessor.cpp": ("31d2c1e9ecce0062edf1922ca21be5b5c42fb375d4cefbf9463de0e6f1119330",
                                          {"PixelProcessor::routine": "pixel"}),
            "Device/VertexProcessor.cpp": ("9937675cdb55b3067afdb2855c0fa7eb35f01dc54cf1c052a8240c0c745d054a",
                                           {"VertexProcessor::routine": "vertex"}),
            "Device/SetupProcessor.cpp": ("c631af4ef99542cca0561582d022298d1f2684bffb8a28cebe661f94105a7ae5",
                                          {"SetupProcessor::routine": "setup"}),
        })
    files = set()
    for rel, (pin, methods) in probes.items():
        path = Path("external/swiftshader/src") / rel
        code = verified(path, pin)
        for method, label in methods.items():
            check(code.count(method + "(") == 1, "Ambiguous SwiftShader method " + method)
            pos = code.index("\n{\n", code.index(method + "(")) + 3
            code = code[:pos] + f'\tH4Span h4Span("{label}");\n' + code[pos:]
        write(out / path.name, prefix + "\n" + code)
        files.add(path)
    return files


def small_pixel_source():
    code = verified(Path("external/swiftshader/src/Device/PixelProcessor.cpp"),
                    "31d2c1e9ecce0062edf1922ca21be5b5c42fb375d4cefbf9463de0e6f1119330")
    # Check the normal cache first. A full-size draw can promote a program.
    # State equality compares the hash and then the entire States block.
    lookup = "auto routine = routineCache->lookup(state);"
    label = '"PixelRoutine_%0.8X"'
    insert = "routineCache->add(state, routine);"
    check(code.count(lookup) == code.count(label) == code.count(insert) == 1 and
          code.count("if(hash != state.hash)") == 1, "Unexpected pixel routine cache")
    code = code.replace(lookup, lookup + """
    if(routine) { return routine; }
    auto key = state;
    bool small = false;
    if(attachments.colorBuffer[0] && state.multiSampleCount == 1)
    {
        const auto extent = attachments.colorBuffer[0]->getMipLevelExtent(0);
        small = extent.width <= 192 && extent.height <= 192;
        if(small)
        {
            key.hash ^= 0x9e3779b9u;
            routine = routineCache->lookup(key);
        }
    }""")
    return code.replace(label, 'small ? "SmallPixel_%0.8X" : ' + label).replace(
        insert, "routineCache->add(key, routine);")


def ui_codegen_source():
    llvm = verified(Path("external/swiftshader/src/Reactor/LLVMJIT.cpp"),
                    "e0b7f58cc4a9b387bcc34bef7d9f1dd457b4505d7b8a0e37cd097934fabe1691")
    old = "out.setCodeGenOptLevel(toLLVM(rr::getPragmaState(rr::OptimizationLevel)));"
    check(llvm.count(old) == 1, "Unexpected LLVM JIT policy")
    # Identify the current process once, without enumerating peers or logging arguments.
    # Only alter the local machine-code builder. Preserve all shader IR passes.
    policy = """static const bool systemUI = []() {
        constexpr char expected[] = "com.android.systemui";
        char name[sizeof(expected)] = {};
        int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
        if(fd < 0) return false;
        auto n = read(fd, name, sizeof(name));
        close(fd);
        if(n != sizeof(name) || std::memcmp(expected, name, sizeof(name)) != 0) return false;
        __android_log_print(4, "J72UiJit", "local codegen none");
        return true;
    }();
    out.setCodeGenOptLevel(systemUI ? llvm::CodeGenOpt::None :
                           toLLVM(rr::getPragmaState(rr::OptimizationLevel)));"""
    return ('#include <fcntl.h>\n#include <unistd.h>\n#include <cstring>\n'
            'extern "C" int __android_log_print(int, const char *, const char *, ...);\n'
            + llvm.replace(old, policy))


def geometry_source(small=False, *, system_ui=False):
    check(not (small and system_ui), "Expected geometry only for SystemUI")
    llvm = verified(Path("external/swiftshader/src/Reactor/LLVMJIT.cpp"),
                    "e0b7f58cc4a9b387bcc34bef7d9f1dd457b4505d7b8a0e37cd097934fabe1691")
    call = "llvm::orc::IRCompileLayer compileLayer(session, objectLayer, "
    builder = "JITGlobals::get()->getTargetMachineBuilder()"
    old = call + "std::make_unique<llvm::orc::ConcurrentIRCompiler>(" + builder + "));"
    check(llvm.count(old) == 1, "Wrong LLVM compile layer")
    # Select by Reactor entry point on a local copy. Never change shared
    # compiler state. Only the optional small-target test adds pixel routines.
    new = """auto target = JITGlobals::get()->getTargetMachineBuilder();
        if(name && (std::strncmp(name, "VertexRoutine_", 14) == 0 ||
                    std::strcmp(name, "SetupRoutine") == 0))
        {
            target.setCodeGenOptLevel(llvm::CodeGenOpt::None);
        }
        """ + call + "std::make_unique<llvm::orc::ConcurrentIRCompiler>(std::move(target)));"
    if small:
        new = new.replace('std::strcmp(name, "SetupRoutine") == 0',
                          'std::strcmp(name, "SetupRoutine") == 0 || std::strncmp(name, "SmallPixel_", 11) == 0')
    if system_ui:
        # Keep the existing shader optimizations outside these two generators.
        new = """auto target = JITGlobals::get()->getTargetMachineBuilder();
        static const bool systemUI = []() {
            constexpr char expected[] = "com.android.systemui";
            char process[sizeof(expected)] = {};
            int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
            if(fd < 0) return false;
            auto n = read(fd, process, sizeof(process));
            close(fd);
            return n == sizeof(process) && std::memcmp(expected, process, sizeof(process)) == 0;
        }();
        if(systemUI && name)
        {
            const bool vertex = std::strncmp(name, "VertexRoutine_", 14) == 0;
            const bool setup = std::strcmp(name, "SetupRoutine") == 0;
            if(vertex || setup)
            {
                target.setCodeGenOptLevel(llvm::CodeGenOpt::None);
                static std::atomic<unsigned> logged{0};
                const unsigned bit = vertex ? 1 : 2;
                if(!(logged.fetch_or(bit, std::memory_order_relaxed) & bit))
                    __android_log_print(4, "J72UiGeom", "%s", vertex ? "vertex" : "setup");
            }
        }
        """ + call + "std::make_unique<llvm::orc::ConcurrentIRCompiler>(std::move(target)));"
        llvm = ('#include <atomic>\n#include <fcntl.h>\n#include <unistd.h>\n'
                'extern "C" int __android_log_print(int, const char *, const char *, ...);\n' + llvm)
    return "#include <cstring>\n" + llvm.replace(old, new)


def generate(commands, out, jit=2, short_spin=False, all_queues=False, swizzle=False, fair_workers=False,
             fast_codegen=False, two_clusters=False, sf_workers=None, timing=False, geometry=False, small=False,
             ui_codegen=False, ui_timing=False, ui_geometry=False):
    check(not ui_geometry or not (ui_codegen or geometry or small), "Select only one compiler policy")
    geometry = geometry or ui_geometry
    check(not (timing and ui_timing), "Select one diagnostic clock")
    timing = timing or ui_timing
    check(not (geometry and small), "Select only one geometry profile")
    geometry = geometry or small
    if timing or geometry:
        check(jit == 1 and swizzle and sf_workers is None and not
              (short_spin or all_queues or fair_workers or fast_codegen or two_clusters or (timing and geometry)),
              "Select one experiment with the unchanged conversion profile")
    if sf_workers is not None:
        check(sf_workers in (1, 2) and jit == 1 and swizzle and
              not (short_spin or all_queues or fair_workers or fast_codegen or two_clusters),
              "Compositor worker test requires the unmodified conversion profile")
    log = verified(commands, "0272f241811f1d449084f44639b04ad213393e2c8111a251e998a0012f19976c")
    out = out.absolute()
    check(out.parent.is_dir() and not out.is_symlink() and not any(c in str(out) for c in " $\n:"),
          "Use a new private build directory with a simple path")
    out.mkdir(mode=0o700, exist_ok=True)
    check(out.stat().st_uid == os.getuid() and not out.stat().st_mode & 0o077, "Private build required")
    driver_sources(out, all_queues)
    measured = time_sources(out, ui=ui_timing) if timing else set()
    if ui_codegen:
        check(jit == 1 and swizzle and sf_workers is None and not
              (short_spin or all_queues or fair_workers or fast_codegen or two_clusters or timing or geometry or small),
              "SystemUI test requires the standard swizzle driver")
        write(out / "LLVMJIT.cpp", ui_codegen_source())
    if geometry:
        write(out / "LLVMJIT.cpp", geometry_source(small, system_ui=ui_geometry))
    if small:
        write(out / "PixelProcessor.cpp", small_pixel_source())
        measured.add(Path("external/swiftshader/src/Device/PixelProcessor.cpp"))
    if two_clusters:
        check(jit == 1 and swizzle and not (short_spin or all_queues or fair_workers or fast_codegen),
              "Two-cluster trial requires the per-instance swizzle profile")
        device = Path("external/swiftshader/src/Device")
        verified(device / "Renderer.hpp", "2e6c5fdccd5275b895317ca43261817ce9ef03742d49a75f3b985fb834b744e4")
        verified(device / "QuadRasterizer.cpp", "fd08acf248093edf4094a03255fd59e64a70d7bc270a4f7f704d756f4d50e574")
        renderer = verified(device / "Renderer.cpp", "4a9cef99d283ad4763b4bf1bbf530b57d8d2b39609098d2ddcf32b2276ab8183")
        # Keep all shared structures unchanged. Use the same two lanes for
        # ticket allocation, cancellation, completion, occlusion and row stride.
        check(renderer.count("cluster < MaxClusterCount") == 5
              and renderer.count("cluster, MaxClusterCount, draw->data") == 1, "Unexpected rasterizer")
        renderer = renderer.replace("cluster < MaxClusterCount", "cluster < 2")
        renderer = renderer.replace("cluster, MaxClusterCount, draw->data", "cluster, 2, draw->data")
        write(out / "Renderer.cpp", renderer)
    if fast_codegen:
        check(jit == 1 and swizzle and not (short_spin or all_queues or fair_workers),
              "Fast code generation requires the per-instance swizzle profile")
        # Retain the shader IR transforms, including SROA and InstCombine.
        # This experiment changes only the LLVM machine-code pass selection.
        llvm = verified(Path("external/swiftshader/src/Reactor/LLVMJIT.cpp"),
                        "e0b7f58cc4a9b387bcc34bef7d9f1dd457b4505d7b8a0e37cd097934fabe1691")
        setting = "case 1: return llvm::CodeGenOpt::Less;"
        check(llvm.count(setting) == 1, "Unexpected LLVM codegen selection")
        write(out / "LLVMJIT.cpp", llvm.replace(setting, "case 1: return llvm::CodeGenOpt::None;"))
    if swizzle:
        blit = verified(Path("external/swiftshader/src/Device/Blitter.cpp"),
                        "b462012898c995cbcae4538e7d56a766b7b9cb6b871f0d3d4b9e1ce76332a7fe")
        point = "bool doFilter = (filter != VK_FILTER_NEAREST);"
        check(blit.count(point) == 1, "Unexpected blit layout")
        patch = verified(Path(__file__).with_name("h4-swizzle.inc"),
                         "342023592f4a491ea6d93dfdea25c48244970a968266d7e04f509c33e85ba46e")
        write(out / "Blitter.cpp", blit.replace(point, patch.lstrip() + "\n\t" + point))
    if sf_workers is not None:
        cfg = verified(Path("external/swiftshader/src/System/SwiftConfig.cpp"),
                       "cb3c9d010f955e7165578f024b903f11a670b1aec97518a8464a27da53c7acc1")
        write(out / "SwiftConfig.cpp", sf_config(cfg, sf_workers))
    if fair_workers:
        check(swizzle and not all_queues and jit == 1 and not short_spin, "Expected the H4 swizzle profile")
        cfg = verified(Path("external/swiftshader/src/System/SwiftConfig.cpp"),
                       "cb3c9d010f955e7165578f024b903f11a670b1aec97518a8464a27da53c7acc1")
        hook = "cfg.setWorkerThreadInitializer([](int) {"
        check(cfg.count(hook) == 1, "Unexpected Marl worker initializer")
        includes = "#include <cstring>\n#include <stdlib.h>\n#include <sys/resource.h>\n#include <unistd.h>\n#include <pthread.h>\n"
        change = """
        // The compositor's main thread retains its display priority.
        const char *process = getprogname();
        if(process && std::strcmp(process, "surfaceflinger") == 0 && gettid() != getpid())
        {
            if(getpriority(PRIO_PROCESS, 0) < 0)
                setpriority(PRIO_PROCESS, 0, 0);
            if(getpriority(PRIO_PROCESS, 0) == 0)
                pthread_setname_np(pthread_self(), "J72tSFWorker");
        }"""
        write(out / "SwiftConfig.cpp", includes + cfg.replace(hook, hook + change))
    if short_spin:
        scheduler = verified(Path("external/swiftshader/third_party/marl/src/scheduler.cpp"),
                             "325fc74c964c8e44c7f4b07c962012516f81b7102cc487919c86c5a2695669d5")
        wait = "constexpr auto duration = std::chrono::milliseconds(1);"
        check(scheduler.count(wait) == 1, "Unexpected worker polling loop")
        write(out / "scheduler.cpp", scheduler.replace(
            wait, "constexpr auto duration = std::chrono::microseconds(50);"))
    pragma = verified(Path("external/swiftshader/src/Reactor/Pragma.cpp"),
                      "5622ec2b3345bcabd829b0ffcac4621b6bc0026dacdb14b9b247431aaa4065ba")
    check(pragma.count("int optimizationLevel = 2;") == 1, "Unknown JIT level")
    write(out / "Pragma.cpp", pragma.replace("int optimizationLevel = 2;", f"int optimizationLevel = {jit};"))
    headers(out)
    prefix = "out-j72t/soong/.intermediates/"
    ninja = [f"builddir = {out}", "rule cc", "  command = $args",
             "  description = CC $in", "  depfile = $out.d", "  deps = gcc"]
    libraries = {}
    clang = Path("prebuilts/clang/host/linux-x86/clang-r547379/bin")
    for line in log.splitlines():
        crt = " -o " + prefix + "bionic/libc/crt" in line
        if " -c " not in line or not (crt or " -o " + prefix + "external/swiftshader/" in line):
            continue
        argv = shlex.split(line.removeprefix("PWD=/proc/self/cwd "))
        check(Path(argv[0]).parent == clang and argv[0].split("/")[-1] in ("clang", "clang++"),
              "Unknown compiler")
        obj = argv[argv.index("-o") + 1]
        source = Path(argv[-1])
        check(source.is_file() and str(source).startswith(("external/swiftshader/", "bionic/libc/arch-common/bionic/crt")), "Missing source " + str(source))
        lib = obj.split("/obj/")[0].split("/")[-2]
        libraries.setdefault(lib, []).append(obj)
        argv = [a.replace("out-j72t/", str(out) + "/") for a in argv]
        # Produce native objects and bound link memory on a 16 GiB host.
        if source in measured or source.name in ("VkDeviceMemoryExternalAndroid.cpp", "VkPhysicalDevice.cpp", "VkSemaphore.cpp") or (
                source.name == "SwiftConfig.cpp" and (fair_workers or sf_workers is not None)) or (
                source.name == "LLVMJIT.cpp" and (fast_codegen or geometry or ui_codegen)) or (
                source == Path("external/swiftshader/src/Device/Renderer.cpp") and two_clusters) or (
                source.name == "Blitter.cpp" and swizzle) or (
                source.name == "Pragma.cpp" and jit != 2) or (
                source.name == "scheduler.cpp" and lib == "swiftshader_marl" and short_spin):
            argv[-1:] = ["-I" + str(source.parent), str(out / source.name)]
            source = out / source.name
        if lib == "vulkan.pastel":
            argv[-1:-1] = ["-ivfsoverlay", str(out / "overlay.json")]
        if swizzle and source.parent == out:
            argv[-1:-1] = [f"-ffile-prefix-map={out}=j72t-h4"]
        argv[-1:-1] = ["-g0", "-fno-lto"]
        target = obj.replace("out-j72t/", str(out) + "/")
        check(argv[argv.index("-MF") + 1] == target + ".d", "Unexpected dependency output")
        ninja += [f"build {target}: cc {source}", "  args = " + shlex.join(argv).replace("$", "$$")]
    check(sum(map(len, libraries.values())) == 1471, "Missing compilation inputs")
    for lib, objects in libraries.items():
        ninja.append("build " + lib + ": phony " + " ".join(objects).replace("out-j72t/", str(out) + "/"))
    write(out / "driver.ninja", "\n".join([f"builddir = {out}/driver", *ninja[1:]]) + "\n")
    write(out / "objects.txt", "\n".join(f"{lib} {obj.replace('out-j72t/', str(out) + '/')}"
                                         for lib, objects in libraries.items() for obj in objects) + "\n")
    print({k:len(v) for k,v in libraries.items()})


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commands", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("--jit", choices=[1, 2], type=int, default=2)
    parser.add_argument("--short-spin", action="store_true")
    parser.add_argument("--all-queues", action="store_true")
    parser.add_argument("--swizzle", action="store_true")
    parser.add_argument("--fair-workers", action="store_true")
    parser.add_argument("--fast-codegen", action="store_true")
    parser.add_argument("--two-clusters", action="store_true")
    parser.add_argument("--sf-workers", type=int, choices=(1, 2))
    parser.add_argument("--timing", action="store_true")
    parser.add_argument("--geometry", action="store_true")
    parser.add_argument("--ui-codegen", action="store_true")
    parser.add_argument("--ui-timing", action="store_true")
    parser.add_argument("--ui-geometry", action="store_true")
    parser.add_argument("--small", action="store_true")
    args = parser.parse_args()
    generate(args.commands, args.build, args.jit, args.short_spin, args.all_queues, args.swizzle,
             args.fair_workers, args.fast_codegen, args.two_clusters, args.sf_workers, args.timing, args.geometry, args.small, args.ui_codegen, args.ui_timing, args.ui_geometry)
