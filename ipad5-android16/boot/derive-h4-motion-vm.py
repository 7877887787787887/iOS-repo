"""Build a disposable motion or log-retention overlay for the pinned KVM disk."""
import argparse
import gzip
import hashlib
import mmap
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
from typing import NamedTuple

policy = runpy.run_path(str(Path(__file__).with_name("h4-vm-policy-guest.py")))
DISK = "1e986b5497c1eca8e2879206a2afa1c3caf95920ed187ace5f9135fe0df9525a"
GUEST = "cd34a6844f25a4c43853aa072366c6358f06b139a26fe5ec078960684b042c12"
SYSTEM = "38fa239fbd5fa8cb57b881029152d312aa35ebb7889423294c76ba89ef89614a"
BEFORE = "d7d10e166d3f89ad4b18057dc7aa43390100339f6ee80da5fd89dfc7e66f3f77"
AFTER = "6b3eaccfc4e1213b2cacdc17e834ca4fea6268a25ed20e07e1e5e07d3ddf73a4"
DELTA = "24999a4e8ed898c9c4e1b0c9257921940beac375cbaf38fc0e2462168cbd9427"
RAMDISK = "19f17ac84ba0257abd387f7f4875f9829775647b2d58569aa6c579625c2273a9"
OFFSET = 94799872 * 512
B = 4096
CLUSTER = 65536
# Inode 14 in this fixture starts with a contiguous 28,891-block extent.
VENDOR_BLOCK = 358035
CHANGES = (0, 1, 2, 3, 37, 28877, 28884, 28885, 28886)


class Parent(NamedTuple):
    disk: str
    size: int
    guest: str
    system: str
    vendor: str


STOCK = Parent(DISK, 524288, GUEST, SYSTEM, BEFORE)


class Profile(NamedTuple):
    vendor: str
    delta: str
    ramdisk: str
    changes: tuple[int, ...]
    parent: Parent = STOCK
    system: str = ""

    @property
    def target_system(self):
        return self.system or self.parent.system

    def outer_block(self, n):
        if not self.system:
            if 0 <= n <= 28890:
                return VENDOR_BLOCK+n
            # Inode 14 maps the last logical block (32767) immediately
            # before its second extent. Never overwrite that block.
            if self == SCROLL_TILES and n in (28892, 28893):
                return 386927+(n-28891)
            if self in (HALF, QUICK) and 28891 <= n <= 28901:
                return 386927+(n-28891)
            raise ValueError("Unexpected vendor extent")
        if self is FILES:
            for lo, hi, physical in FILES_EXTENTS:
                if lo <= n <= hi:
                    return physical + n - lo
            raise ValueError("Unexpected Files system extent")
        if self is PRESS_TRACE or self is WALL or self is PLAIN:
            # Inode 13 in the pinned 665 overlay. Only the extents needed
            # by Launcher3 and the associated filesystem metadata.
            if n in PRESS_BLOCKS:
                for lo, hi, physical in PRESS_EXTENTS:
                    if lo <= n <= hi:
                        return physical + n - lo
            raise ValueError("Unexpected launcher system extent")
        # The 650 KVM fixture maps this extent of inode 13 linearly.
        if self != GRID or not 187604 <= n <= 220115:
            raise ValueError("Unexpected system extent")
        return 196864+(n-187604)


MOTION = Profile(AFTER, DELTA, RAMDISK, CHANGES)
HISTORY = Profile(
    "7363002055f17719f7910730f9f2fa7e9aa66516dc7f9c82384eff8db28853d0",
    "103b21ac86dbeb6eb1ee0c0abc7a07e99b7356a748dbae4a1561787744a34fc2",
    "8f00a0d6f881e8354b76caf8f0f344afdcbbcdb3715367cfde3c1a30187ce0f2",
    (21, 10750))
FEEDBACK = Parent(
    "6893ef0185856a628a8f6953412787c1d9816792e54264cacc89670ea5567962", 26214400,
    "515de5f160ec5ee03d780c34ad149ba105813478808ee733d8ae4702a649a5b2",
    "7b258fa182a3f3d69c0103f08eac995b80aaebdc070154137a5ca0ba7cd5d27b", HISTORY.vendor)
LAUNCH = Profile(
    "cb97f052dfd9788a889eb9bd28c6f0bcc8adbe567c0198f41209b4f8c9f1c396",
    "0dd98a7d8e5b82f30e7da7ab02fad12c15d42e491f57cb1c35074f2a6b792638",
    "252b423563aee2c4eefacc472bf7449ed05d2adba8e6985e348d2db5f414a017",
    CHANGES, FEEDBACK)
DIRECT = Profile(
    "a537b8d714e9179963876a903349bb70a7ff7f2dec597e0bfeaf2cc0c4dbc3dc",
    "f32deb02a649a0fdebfd82258a6c2399352e041c9d45590f9c28514df35a7245",
    "62f6589e5c8f8d8046de025dd4adaf76520684a2f24319fd2895c3e5d9f25a02",
    (0, 1, 2, 3, 37, 8935, 8936, 8939, 8940, 8948, 8949, *range(8954, 8998),
     *range(28865, 28875), 28876, 28877, 28884, 28885, 28886), FEEDBACK)
SCALE = Profile(
    "137b61cbdfa87d3cd419e83f00b451cb81385d5e6a1e6b3b815cab5d33148d1b",
    "609c87778abca298231412340bbeda6bc8c415301c523d4d39dac0527ca31346",
    "75f4701cff0b5397eb6e107739c33069773991654a9bd56c88a79ee675516e9d",
    (0, 1, 2, 3, 37, 8935, 8936, *range(8939, 8998),
     *range(28865, 28875), 28876, 28877, 28884, 28885, 28886), FEEDBACK)
SOLID = Profile(
    "8f8e0854512b17c819d584e288ca58854e3942b97e55d9291ac7841c660980b8",
    "969e16d085052ba1d85067fd006e74807befe72455fc9caefe8cdcf7c4064dd1",
    "10c499db8350ed0bb03156319d255e65bf3d482883c55f631f6c77389f457369",
    (0, 1, 2, 3, 37, 8935, 8936, *range(8939, 8998),
     *range(28865, 28875), 28876, 28877, 28884, 28885, 28886), FEEDBACK)
GRID = Profile(
    SOLID.vendor, "fc2ed015f6320c8dcb9bca5bca28a2c1ed77d1488cbd712304f11bb6780542d7",
    "ec9247685efd523952f17af7d2e7fce82e14660523da40076e47c6f17cba9f57",
    (*range(203309, 203422), *range(203446, 203458)),
    Parent("6ddb53e3000fd1afa08c2044b4a7f65e2f5efa260b5b517ff49ab358b4dbb4f9", 917504,
           SOLID.ramdisk, FEEDBACK.system, SOLID.vendor),
    "d191ed72307f0c5e24a258461c69eb0aa3b360305386c628d8c01ba9566a7b28")
BANDS = Profile(
    "b6b91084e242f733ef983cd0bb90c4f5138c4fd7662f4a9bf37b56d07df1b093",
    "996fdf7aec0226936add3e187406eba71d01dff89d35ccd8139832f965b622a7",
    "10c7c7827610443d71e57ab8acfc95351f0c5b6ea26d25e0c55dac7cd47c0ef3",
    (0, 1, 2, 9, *range(8935, 8998), *range(28865, 28877), 28887, 28888),
    Parent("d0927710674135a4d5e293f9fa3a430abce0a6360828476efefa9f961b73e222", 917504,
           GRID.ramdisk, GRID.system, GRID.vendor))
SHADE = Profile(
    "a0bc5a5c45ecae49e7c23386c2b1d8fc77d9e07b3d6f5108eeddfb0f6168dd74",
    "27fb9ce00e6fec68ee61158f782bb128eb7faacd16abac700e79018abbc3384f",
    "45b1c78c0ce032afb2179109dc464fc1c69a060a4d39d20f7ca043cd2b835f6e",
    BANDS.changes, BANDS.parent)
LIFT = Profile(
    "b7ed4ce4f2f0477929d941772cc59aaf7c8aacbe653fc9e7c96d9381c9a573f0",
    "6bb4b6619cff62c98739a48e6badf25b0cd389d2953e03346b06008f8071671d",
    "e33465b7de941a89a74c1d1d18e28a133ef53a36ea5afb701e61d9e6c8990203",
    BANDS.changes, BANDS.parent)
# This experiment changes only the VM mapping library. Its parent retains
# the 656 composer. No device exporter accepts this profile.
REUSE = Profile(
    "f187275cf93ca5512cf7029bc192544ebc302ecae1465ef6fe486089cc6fa2d2",
    "56f31ef4c5d71b367e46a5d88c032bd2466ded38cba98818a19ee2b1afd04373",
    "a1cd8d4d50adeb0d5c8fd156e6c3595f0ff293adfdb8d2095661ca33d4aff72e",
    (0, 33, 8998, 8999, *range(20158, 20180)),
    Parent("68df08f80d6f161e755f83f04ea6ea8a4d23ebf85282c2ddad9d5548cc8c0dfd", 851968,
           LIFT.ramdisk, LIFT.target_system, LIFT.vendor))
SHIFT = Profile(
    "c1e936222416152ca690bdf9c14b3a5276e494aea1e27aeecff413989e507454",
    "cbd6c0c97f11fd9b7492bd1fcc0879be9814915feacf06512475ce99e1a8e47a",
    "fbfa863b952a9ce8db82cb2bf36f5b495709f22d5f40750ab1ece09b75108392",
    (18, 10609),
    Parent("afd42b420da0c2dd4e63417c55d346eb237e34488cdcb3345a4b006e6c0d9234", 655360,
           REUSE.ramdisk, REUSE.target_system, REUSE.vendor))
HALF = Profile(
    "f65700d90d2768dea0cea02dfcb5aad3c4bfe6cfb8769af17dbf1c36218ed5d9",
    "6ebc1ef148a90f411ab6b93d7ad8f88727ffbb468558451089be06268c314fb5",
    "43e20b58616b87e430ea983dd1b647faed4860fca2d0dd339d91452d608825c6",
    (0, 1, 2, 3, 37, 28877, 28889, 28890, 28891),
    Parent("8c1037d9cc1415dbb4a66e382d23ce970ee61502c7dcc2928e1da9650ea73dcb", 458752,
           SHIFT.ramdisk, SHIFT.target_system, SHIFT.vendor))
FADE = Profile(
    "80967006bcbb9033094390071e2df69d9bd724560fbbcc75af963d8e75b29011",
    "0f924a4a65bfcaf8f4bcee5a6a637dddb4d06a720dd1af00d1ecc0607877f080",
    "6790919b95f7a316e1e35f3416a3fca927ec81b79c6ac48e29156d691fd1a3cb",
    (28884, 28885, 28886),
    Parent("ad2a1d821392fab4198cb3841df97f10294fecd9e3f91a531f1155a2feb2d583", 524288,
           HALF.ramdisk, HALF.target_system, HALF.vendor))
# Isolate the SystemUI resources on the 656 composer. This VM has the
# original allocator, window scales and compositor phase.
FADE_ONLY = Profile(
    "5d27c746deda3da8b853c5ad6b550824c8046831579c94ed3bcbf5557178109e",
    FADE.delta, "65c8b811c89ad636d5a67fb774893349fa1818949554010de63ec97615476098",
    FADE.changes, REUSE.parent)
TILES = Profile(
    "6455adefeabd60263b53d129d549d4899116c17ac2fab7fb5da5dcbe82e8faf1",
    "b5cd53c90f2499767fb5f346eef72c5c36ffadb257c784803ad177c0f7af04bb",
    "508b9641a738277e5a7d3f23fce343024482286d648a44b065b2785a115edc23",
    (0, 8935, 8936, 8939, 8940, *range(8947, 8998), *range(28865, 28876), 28887),
    Parent("16dec3c08a8808d2c0df174f941914efc9e70e76bf16bc27f2f492d0e71b686a", 393216,
           FADE_ONLY.ramdisk, FADE_ONLY.target_system, FADE_ONLY.vendor))
ROWS = Profile(
    "1165564a349b0358558551b9da7a47d557a1fb63370d32fd1d6482493316e805",
    "6892fe7bd8dca56b592b4fb49a48a4c0b7b70e5ceb79f74436f0423c364d3393",
    "851ee9a86c1ab8a31fe27413775a9db160e3f43aba3fcb382d511e6573d887df",
    (0, 9, 8935, 8936, 8939, 8940, *range(8947, 8998), *range(28865, 28877), 28887, 28888),
    TILES.parent)
PRESS_EXTENTS = (
    (0, 24279, 8488), (57047, 89558, 65792), (187604, 220115, 196864),
    (252627, 269010, 278528), (269011, 294928, 295169),
    (294937, 327680, 321087), (334144, 334614, 387225))
PRESS_RANGES = (
    (0, 2), (70387, 70508), (72196, 72198), (197221, 197227), (262156, 262157),
    (263866, 266161), (266162, 266730), (266732, 266754), (266761, 266806),
    (287007, 287016), (314489, 318744), (318745, 318770), (327680, 327681),
    (334612, 334613))
PRESS_BLOCKS = frozenset(n for lo, end in PRESS_RANGES for n in range(lo, end))
PRESS_TRACE = Profile(
    ROWS.vendor, "f93f218304a27b0a8bf22a14a8f2e740d69509deec23148dd967bed5060bc47c",
    "f19d4957d45ba5d8dc9f90d2f05ad8502c288368db98d57e1a0399c724b0bd3c",
    tuple(sorted(PRESS_BLOCKS)),
    Parent("6256ed66a84146c7c21277d9ca07ed646d66ec595c82052cec840af79e2d093d", 851968,
           ROWS.ramdisk, ROWS.target_system, ROWS.vendor),
    "714a03b9dd8cbf7d8b7205058b8d2ace7ead1aca1382995e7e3f26f5c18e6fe4")
HOME_PARENT = Parent(
    "0da99e0a592708b2c853ab897cf148c9e7cb68794349dc08c8c854f4af19273a", 31391744,
    PRESS_TRACE.ramdisk, PRESS_TRACE.target_system, PRESS_TRACE.vendor)
HOME_MAP = Profile(
    "f974c3ce488ee8787caa709c3cc5ba24e27a9ecc8e20f99fbe3df4167a1cbd23",
    "437ddf85bd739fc29f5896dffff916cbddc1dd47a8a1d3b57f1905df85d71bc1",
    "99ae0248cb5866e0499030b616fc95bca4168ed38d324a6b59ec935ce833d8f8",
    (0, 33, 8998, 8999, *range(20158, 20180)), HOME_PARENT)
HOME_HOLD = Profile(
    "93d8c4f1790df247d446bf71a6711a48c99128c66b9b2ee94c6c15cdbb6a4e7c",
    "88456d53f347b11fd31bd71b33e2a171382dae3c0974c96ba3be6203876e89da",
    "d7cd06ac747dfc1c9bfa822af441f6ca8efcde4d0f71796bde794808f3469c86",
    HOME_MAP.changes, HOME_PARENT)
HOME_MAPPERS = {
    HOME_MAP: "155eb82b26b5f0c85a959b89d594fc96292a6e6c357fb0ae0f00af2d5382919e",
    HOME_HOLD: "cac743b54436a593ce65c596d1ef1d0c32981c07cc6ff04ced1ce02abf4cb0d1",
}
WALL_RANGES = (
    (262156, 262157), (266596, 266605), (266680, 266681), (266687, 266688), (266753, 266754),
    (266773, 266774), (266805, 266806), (315186, 315189), (315190, 315304), (315305, 315320),
    (315321, 315413), (315414, 315422), (315423, 315453), (315454, 315476), (315477, 315535),
    (315536, 315653), (315654, 315801), (315802, 315878), (315879, 316067), (316068, 316141),
    (316142, 316147), (316152, 316242), (316243, 316245), (316246, 316314), (316315, 316457),
    (316458, 316665), (316666, 316694), (316695, 316724), (316725, 316896), (316897, 316902),
    (316903, 316930), (316931, 317101), (317102, 317131), (317132, 317183), (317184, 317418),
    (317419, 317450), (317451, 317499), (317500, 317534), (317535, 317542), (317543, 317561),
    (317562, 317584), (317585, 317707), (317708, 317972), (317973, 318007), (318008, 318099),
    (318100, 318154), (318155, 318215), (318216, 318265), (318266, 318324), (318325, 318326),
    (318327, 318329), (318331, 318335), (318336, 318337), (318339, 318340), (318342, 318343),
    (318345, 318346), (318347, 318541), (318675, 318676), (318679, 318680), (318687, 318688),
    (318690, 318691), (318697, 318698), (318699, 318744), (318769, 318770), (334612, 334613),
)
WALL = Profile(
    HOME_MAP.vendor, "c3fb5eb84b52b1bbb03281eda468da1b3293213553bba19b32ee9f40c9c562dc",
    "f43266dbd33ee447c7c8b41dbe145b848a145958841eaf11fc1b5bcf239845a8",
    tuple(n for lo, end in WALL_RANGES for n in range(lo, end)),
    Parent("ef6c3aa65100d621f87a133363686dd2b5047ecf586a19d45d17533b240ac0bd", 655360,
           HOME_MAP.ramdisk, HOME_MAP.target_system, HOME_MAP.vendor),
    "f3be37bf906dc948c42132322bf73d383a847a42c86159d67929becea6a777dc")
PLAIN_RANGES = (
    (0, 1), (262156, 262157), (266596, 266605), (266680, 266681), (266687, 266688),
    (266753, 266754), (266773, 266774), (266805, 266806), (315186, 315189), (315190, 315304),
    (315305, 315320), (315321, 315413), (315414, 315422), (315423, 315453), (315454, 315476),
    (315477, 315535), (315536, 315653), (315654, 315801), (315802, 315878), (315879, 316067),
    (316068, 316141), (316142, 316147), (316152, 316242), (316243, 316245), (316246, 316314),
    (316315, 316457), (316458, 316665), (316666, 316694), (316695, 316724), (316725, 316889),
    (316890, 316896), (316897, 316902), (316903, 316930), (316931, 317002), (317003, 317101),
    (317102, 317131), (317132, 317183), (317184, 317418), (317419, 317450), (317451, 317499),
    (317500, 317534), (317535, 317542), (317543, 317561), (317562, 317584), (317585, 317707),
    (317708, 317972), (317973, 318007), (318008, 318099), (318100, 318154), (318155, 318215),
    (318216, 318265), (318266, 318324), (318325, 318326), (318327, 318328), (318331, 318335),
    (318336, 318337), (318339, 318340), (318342, 318343), (318344, 318346), (318347, 318540),
    (318674, 318744), (318769, 318770),
)
PLAIN = Profile(
    ROWS.vendor, "32aa29db9f77be55c7ea8e83aca197b4676b7a45ef441b212ed8008c1704e0bd",
    "c065c1512cdfdadfad2514f86992b4afd31c866e66c5c3c33032e6eb51e20d36",
    tuple(n for lo, end in PLAIN_RANGES for n in range(lo, end)),
    PRESS_TRACE.parent, "49fc096991deee54b9dbeea593fa2df76c930eb57c8c70d22639ed8518c7b690")
OPAQUE = Profile(
    "e890b54f5e97e6d61aa68004480c9edb3e535b178f1b20141a6d8ca4fc5da72b",
    "c5bd33d0eb2e48d282a017195073ca961051127d8c39f2c8f0334b6b9242ad62",
    "5cde268b92091d68610d44d636b83ec17926457380ae908edc22e2866a27eeb1",
    (0, 9, 8935, 8936, 8939, 8940, 8948, 8949, *range(8954, 8998), *range(28865, 28877), 28887, 28888),
    Parent("1071c8ba71640e16a57f33cd172503358f61d8dbcf7c10358ade5450da446976", 15138816,
           PLAIN.ramdisk, PLAIN.target_system, PLAIN.vendor))
# Isolate SurfaceFlinger phase from 659's VM-only held mappings.
PHASE = Profile(
    "542c797365fa36dbf50c7162f5aa961738af91e0a705b0d478b1fa54af8f3178", SHIFT.delta,
    "66d9ea8a02a6fa66f94be26a5f8c6a0f27a1ac69bae9523b0d2087354b38a155",
    SHIFT.changes,
    Parent("d44f48ed2e4783d0cfb389c470c95a4a6f02f1ce6ea0276852e9a759363e31b3", 851968,
           OPAQUE.ramdisk, OPAQUE.target_system, OPAQUE.vendor))
LEAD = Profile(
    "01e1c20f4586a17a3182be40efcea844238c81e6e5f406e4ef604f678c24b62f",
    "27dedbfcce116e0ca7601d83e73b55ee2c76db7759a85896e185c062bff7f3d1",
    "7c558c343efc4398c6f7f9e39ff640d240726bfffe7b798327eb6b0983720e81",
    SHIFT.changes, PHASE.parent)
# Use only the free-space targets from AOSP's 2 GiB tablet recipe. Leave
# initial size, growth limit, maximum heap, zram and LMKD policy alone.
HEAP_PROPS = {"dalvik.vm.heaptargetutilization": "0.75",
              "dalvik.vm.heapminfree": "512k", "dalvik.vm.heapmaxfree": "8m"}
HEAP = Profile(
    "57576d113164130efbbe2ff435606c1f9fd9533bea59642e950e2ccd164b62b4",
    "6671af41bfaf35466d109a4ae82e6e0e8d40d54c179503e7ba1d54245a58942a",
    "6e07bb357e4b13c306efbc3d9ffe463969d5091d4324584e94aa0fc090e9195f",
    SHIFT.changes, PHASE.parent)
# Use Android's existing Zygote pool, with the minimum left at one.
POOL_PROPS = {**HEAP_PROPS, "dalvik.vm.usap_pool_enabled": "true",
              "dalvik.vm.usap_pool_size_max": "2"}
POOL = Profile(
    "2f23d3cb9a6f2f41565ea5abfa13b8ef3e8d0953ce0cd28d7ddca4b28a3c8cdb",
    "b7901f522a64cf208b8027cc7e4a9d19f092bde8d19f57a51e5432f916bcc03c",
    "8e1ff64dd6f8c7e1624b6182cb40bcb557453003838b675f9fb50e3ba3aee65f",
    SHIFT.changes, PHASE.parent)
# Compare the split overlay against the original 673 composer on the 677 heap image.
PARALLEL_FADE = Profile(
    "c56eb226f9908b08066c403b2c3403128be3138e2cd3a3cfb884fe1f3b5ef3e4",
    "56134325c73e9c70bdb6ec62ea43cc1df6aaa3491a7fc1a57e5d9e412def2a1c",
    "2e8b8aac1e3b7ff6e95bcb675df608837931e5ef658f636e7e3e8b3090d62dde",
    (0, 1, 2, 9, 8935, 8936, 8939, 8940, *range(8943, 8998), *range(28865, 28877), 28887, 28888, 28889),
    Parent("1a57bab67c6afdc7a1c390078da8da9248ba09a5cd80337f6d4e007968eb5d02", 458752,
           HEAP.ramdisk, HEAP.target_system, HEAP.vendor))
FLAT_FADE = Profile(
    "ebe13de32bac3933068be3e8a1d8a7585c97ab39c4fbc2e36e8cc2d052f59d0b",
    "5b748cf44e80d1e90af619a202078fb4d0ac5605d039a09f518d263ad4ffc1c8",
    "ab0ac43889534664339565667718c52612002800ab1c4afe9b36407de13850c8",
    (0, 9, 8935, 8936, 8939, 8940, *range(8946, 8998), *range(28865, 28877), 28887, 28888),
    PARALLEL_FADE.parent)
# Files is the first system-only update that extends the sparse outer
# inode. These four allocations belong to this exact parent disk.
FILES_EXTENTS = (
    (0, 1, 8488), (183187, 183197, 192447), (196621, 196621, 205881),
    (327680, 327680, 353830), (334612, 334678, 387693),
    (334679, 334732, 388089), (334733, 334843, 388544), (334844, 336660, 389885))
FILES = Profile(
    HEAP.vendor, "58f6f3e122910320c426bc6a12fd8f0ca6e7c5e475e1c2d7616b18e4222ba542",
    "fa007786983495322083af353374daf7a57ebdd783e843fe391756fa121fe038",
    tuple(n for lo, hi, _ in FILES_EXTENTS for n in range(lo, hi + 1)),
    PARALLEL_FADE.parent, "0c20dde6cb529373d51ea7c0d8699569157f4d87a95737d6fbb736ac4883ea5b")
# Same resource overlay as HALF, applied to the unmodified 677 system.
QUICK = Profile(
    "cc2d2be29f10b61e91767e559310f620274f1d978ff88dd3af5dfcf1b8ecca90",
    "77c966862e741c24044803c87675d045c8874b8948865dce6a3899abb522d12e",
    "81c2342ab1f2d9e23c34eac96bd5c970ea291df06f195f103af5fdcd2defdf61",
    HALF.changes, PARALLEL_FADE.parent)
RESTORE = Profile(
    "1dcd19479b2c916610d38a2a26f2402cefa06e1e6a39a2fc0622d2dee7892d63",
    "4c749f9ed6729b404ca3175174eb285f972fc6300b449b080ce26ab37b275c3f",
    "6624e6c4867467e7c0e2dd64b2aa338f3fc158ffc1dd7cd30187c1cd2682479e",
    (0, 8935, 8936, *range(8939, 8998), *range(28865, 28876), 28887),
    Parent("01d8abcf3911ea6dabfdb9d892fbc84f33b6f2b629459d59f36222f5827127b0",
           524288, QUICK.ramdisk, QUICK.target_system, QUICK.vendor))
# Isolate display scheduling from rendering and heap changes. At 60 Hz
# the paired offsets leave one full period for the app. Moving only the
# app 3 ms earlier gives it 3 ms more before SurfaceFlinger wakes.
RESTORE_PARENT = Parent(
    "4562c8baa5d292ade4ca92bf0c9a12d2b937c15910d138d5605d3da1cd0a1acd", 851968,
    RESTORE.ramdisk, RESTORE.target_system, RESTORE.vendor)
SYNC = Profile(
    "89e7c182c734d8337b33f48395523e713a225f3475f6459d3e3c0872431ab784",
    "b91345192f36f262e9ff2492ee40fb3f64b55206affd1647b1030ee57fac6c30",
    "8e92d63aee88fa4fa56ff4f778694eb75c303af889213698c67242092511d922",
    SHIFT.changes, RESTORE_PARENT)
BUDGET = Profile(
    "f9c319457a4e66bad26086897253fe8c52bd12e4bc7dfb6ac7f72be20539c917",
    "b7213d949a92a25acf296d582a3f3d806ef82240548007dfdf56e10bfb4a9cf0",
    "8da59967d60a68893aa46bdcecafcef313624b009bc1531d29b569e77cc8532c",
    SHIFT.changes, RESTORE_PARENT)
WORK = Profile(
    "59c81b7e7d93fc0ecc15ba5de3f9c1da507959136bad221cd135ac1972ef5cf9",
    "a2706454d0f4691b05ab1b37112d137e64fd9eb3a897537b279acf9f71215f73",
    "df7fde4416136532db94dd7d517ac082fbc2e828a49d8b33b1d1c1183066c181",
    SHIFT.changes, RESTORE_PARENT)
RESTORE_TIMING = {SYNC: "sync", BUDGET: "budget", WORK: "work"}
# Alternate VM-only parent with boot-time SPHAL and ordinary-app tests.
# It keeps its original system, display timing and mapper. Never use this
# vendor or ramdisk in the device exporter.
PROBE_RESTORE = Profile(
    "f56ff9e74ab0bd49bf608951da9a78c1082da0bc0e28675acae5a31b2d8c33a3",
    "8f0d99ccc86ef42faf6f80e52a23465fe2c2c618530c2aa8b218c8d4fa994136",
    "c8ce3cdb3880decd9aba0ddd3bbffbdd262ffaa9c7f27e85bddad436e55a91fb",
    (0, 1, 2, 9, *range(8935, 9000), 10609, 10740, *range(14838, 14845), 14871, 14872, 14873),
    Parent("a0454fb7790c8670ae95ed63df21e28a738f98caffe7b4dba5d0f327638e6382", 983040,
           "2ae33b42b73bf1338fdb3e0ed2336d8567fdd30d3777245c7e176390a6b98db8",
           "79c61830ab6c9886c16eb14ffc728a9cd2b6a95ef1bd7e916780afee2949a2ee",
           "b134756ab1df4a01906c56b24c74058b774e65750b07aeb038ab6466d3ed1d24"))
# Only change the compositor, keeping the 687 guest timing and system.
BAR_BLEND = Profile(
    "777be199615fb328969fe03da713d154175b18563abd4e1c913f2b0a6fd1c481",
    "781fd77562a7d307daac837bf90ba67f31efb819e5eaaa69fcf1a4768fbe91e1",
    "8ca8e15230e65ee2f44a1a21d5c626e83b16a14d4e7a0acf83100c34add3dd8e",
    (0, 9, 8935, 8936, 8939, 8940, 8949, *range(8955, 8998), *range(28865, 28877), 28887, 28888),
    Parent("9112e0fbd28f528b1a0cf76120d02ea389d75e5a3c9d9bb52bd45aa7444ea0a4",
           458752, SYNC.ramdisk, SYNC.target_system, SYNC.vendor))
# Preserve the 693 driver, tablet heap and system. Only the two digits in
# /build.prop change. Their length is unchanged, so no inode block differs.
HEADROOM = Profile(
    "912fdb8cee0714f4dddbb3bc31c41225e90c0cddc644da821a44fe3ed0b604c5",
    "a772f7ba0a8dff99b410a92ef93732cf0aca9833ac2ebe45f240272b6699447a",
    "2ce8d800beb7a56fe5f986e55d47bbb0c0a6d386b464271985fce316b75c3804",
    (10609,),
    Parent("1772e53f4ee7e49d772ab416423d69ff7f685fa01ac4d6dcb2fcc5861b24c188",
           851968, BAR_BLEND.ramdisk, BAR_BLEND.target_system, BAR_BLEND.vendor))
# The copy-release experiment is VM-only. Keep 695's system and phase offsets.
COPY_RELEASE = Profile(
    "21e961078dcdb90527528b463c856db3cf6c79eafaaff92fab430a8c905ca56b",
    "26ff735a0b7a5b309aa5c49a4f5303a95bf7016d4bbd32ece1faea3a75c1b3c5",
    "9371bb85648649d686a0120464178d7e690d3ab89d3113317be30575d6f91d38",
    (0, 8935, 8936, 8938, 8939, 8940, *range(8948, 8998), *range(28865, 28877), 28888),
    Parent("7104f1bd4efa2e7ae5e51ee73251c216267dcb0951dbc1bd5ef0417ea131e11b",
           393216, HEADROOM.ramdisk, HEADROOM.target_system, HEADROOM.vendor))
# Full-row equality is checked only on private software scanout targets.
STILL_ROWS = Profile(
    "4beaff9675d8fe27d7c995bcdd67b234a6f2741e0497b3b3644c6e6367c40aca",
    "81485b08682d3efd6dce78d03242b01113b2a99c6611c8f80513880044943be2",
    "6a3d10c20477d82ed00d27c93546bf05df823703c48fe16488b9b94acb74141e",
    (0, 8935, 8936, 8938, 8939, 8940, *range(8947, 8998), *range(28865, 28877), 28888),
    Parent("314c7e1274a3a26de3ad301bb8da498a7026005cfda01d4ba463f86614084ca6",
           851968, COPY_RELEASE.ramdisk, COPY_RELEASE.target_system, COPY_RELEASE.vendor))
RESERVE_PROPS = {**HEAP_PROPS, "dalvik.vm.heapmaxfree": "4m"}
RESERVE = Profile(
    "917b46c7894fd86a71e8f81f4d50e14083dd403069b1536620ebfd1af71840dc",
    "e27ea99133d4b2bdacd553c4c7d3920f7cd8b3e23be46e1ae63ca0d4981103cb",
    "50816a6c84b7c16657efe6e7f29730fddf96644694c20da95cd4891726c1535f",
    (10609,),
    Parent("7a92bf080008edf70baebe2cc8bd8293a8691280c906c8fb33e910d24b971db7",
           851968, STILL_ROWS.ramdisk, STILL_ROWS.target_system, STILL_ROWS.vendor))

# Compare against 697 with the same ART heap and display timing.
SCROLL_TILES = Profile(
    "5203ff7c5517431d5a41cbe18bb3d0f0d75f81d38be60c612b3a08a2eb1efc92",
    "40e2a21bb4a50bdaef20d393fa16de3a809f8819a062ab1fa07e0be4209c898c",
    "9bbbf8421a20f9230421494af9ce30daf97d0e7671ebaf8a567fce45a0b44b0a",
    (0, 1, 2, 9, 8935, 8936, 8938, 8939, 8940, 8941, *range(8947, 8998),
     *range(28865, 28877), 28887, 28888, 28892, 28893),
    RESERVE.parent)

# Changed blocks in the system filesystem, including package and ART metadata.
SETTINGS_RANGES = (
    (0, 1), (262157, 262157), (268893, 285553), (285556, 285557), (285559, 285560),
    (285563, 285564), (285566, 285568), (285570, 285571), (285574, 285575), (285577, 285578),
    (285581, 285582), (285584, 285585), (285588, 285589), (285591, 285592), (285595, 285596),
    (285598, 285600), (285602, 285603), (285606, 285607), (285609, 285610), (285613, 285614),
    (285616, 285617), (285620, 285621), (285623, 285624), (285627, 285628), (285630, 285632),
    (285634, 285635), (285638, 285639), (285641, 285642), (285645, 285646), (285648, 285649),
    (285652, 285653), (285655, 285656), (285659, 285660), (285662, 285664), (285666, 285667),
    (285670, 285671), (285673, 285674), (285677, 285678), (285680, 285681), (285684, 285685),
    (285687, 285688), (285691, 285692), (285694, 285696), (285698, 285699), (285702, 285703),
    (285705, 285706), (285709, 285710), (285712, 285713), (285716, 285717), (285719, 285720),
    (285723, 285724), (285727, 285728), (285730, 285731), (285734, 285735), (285737, 285738),
    (285741, 285742), (285744, 285745), (285748, 285749), (285751, 285753), (285755, 285756),
    (285759, 285760), (285762, 285763), (285766, 285767), (285769, 285770), (285773, 285774),
    (285776, 285777), (285780, 285781), (285783, 285785), (285787, 285788), (285791, 285792),
    (285794, 285795), (285798, 285799), (285801, 285802), (285805, 285806), (285808, 285809),
    (285812, 285813), (285815, 285817), (285819, 285820), (285823, 285824), (285826, 285827),
    (285830, 285830), (285833, 285834), (285837, 285838), (285840, 285841), (285844, 285845),
    (285847, 285848), (285851, 285852), (285854, 285855), (285858, 285859), (285862, 285862),
    (285865, 285866), (285869, 285870), (285872, 285873), (285876, 285877), (285879, 285880),
    (285883, 285884), (285886, 285887), (285890, 285891), (285894, 285894), (285897, 285898),
    (285901, 285902), (285904, 285905), (285908, 285909), (285911, 285912), (285915, 285916),
    (285918, 285919), (285922, 285922), (285925, 285926), (285929, 285930), (285932, 285933),
    (285936, 285937), (285940, 285940), (285943, 285944), (285947, 285947), (285950, 285951),
    (285954, 285954), (285957, 285958), (285961, 285962), (285964, 285965), (285968, 285969),
    (285972, 285972), (285975, 285976), (285979, 285979), (285982, 285983), (285986, 285986),
    (285989, 285990), (285993, 285994), (285996, 285997), (286000, 286001), (286004, 286004),
    (286007, 286008), (286011, 286011), (286014, 286015), (286018, 286018), (286021, 286022),
    (286025, 286026), (286028, 286029), (286032, 286033), (286036, 286036), (286039, 286040),
    (286043, 286043), (286046, 286047), (286050, 286050), (286053, 286054), (286057, 286058),
    (286060, 286061), (286064, 286065), (286068, 286068), (286071, 286072), (286075, 286075),
    (286078, 286079), (286082, 286082), (286085, 286086), (286089, 286090), (286092, 286093),
    (286096, 286097), (286100, 286100), (286103, 286104), (286107, 286107), (286110, 286111),
    (286114, 286114), (286117, 286118), (286121, 286122), (286124, 286125), (286128, 286129),
    (286132, 286132), (286135, 286136), (286139, 286139), (286142, 286143), (286146, 286147),
    (286149, 286150), (286153, 286154), (286156, 286157), (286160, 286162), (286164, 286164),
    (286167, 286169), (286171, 287006), (287018, 287067), (287091, 287208), (320446, 327680),
    (327703, 331905), (334612, 334638),
)
SETTINGS_TIMING = Profile(
    SCROLL_TILES.vendor,
    "da2366ba0f5c7d9ed27a6656d5158d42c3131830a9a3e16429ef9810b9b5fe3f",
    "2ce73846d009be3fecd1e2699763a25f626112f7b7120be50fb1d3cbeb126d07",
    tuple(n for lo, hi in SETTINGS_RANGES for n in range(lo, hi + 1)),
    Parent("1c1c5b8ab1722dec43346cff8abe644fedc602c0f3ab4fca4dd62b598b61e731",
           917504, SCROLL_TILES.ramdisk, SCROLL_TILES.target_system, SCROLL_TILES.vendor),
    "6673b6c56a1c2dc93c799cd8095dbd809b8060b6642bf49cba735f93c50ca65d")

SETTINGS_IMAGE = Profile(
    SCROLL_TILES.vendor,
    "3bf7ee1245c3a05c0bdd008aaaaf29444abb31ffce7260bb27cb92edf9e03bc4",
    "f9331880b3b6908324243a6956f58a01841db3986b11fe77f1bab9e64e9e9ee5",
    (0, 1, 262157, *range(287017, 287067), 294915, 294930, *range(320446, 327681),
     *range(327703, 331906), *range(334612, 334640)),
    SETTINGS_TIMING.parent,
    "f115aad85f63e942373c5a4e24575c6a007c8bddc5c0cd35263883f366912c90")

VIEWS_RANGES = (
    (0, 1), (262157, 262157), (266823, 285564), (285566, 285621), (285624, 285625),
    (285627, 285629), (285631, 285632), (285634, 285636), (285638, 285639), (285641, 285643),
    (285645, 285646), (285649, 285650), (285652, 285653), (285656, 285657), (285659, 285661),
    (285663, 285664), (285666, 285668), (285670, 285671), (285673, 285675), (285677, 285678),
    (285681, 285682), (285684, 285685), (285688, 285689), (285691, 285693), (285695, 285696),
    (285698, 285700), (285702, 285703), (285705, 285707), (285709, 285710), (285713, 285714),
    (285716, 285717), (285720, 285721), (285723, 285725), (285727, 285728), (285730, 285732),
    (285734, 285735), (285737, 285739), (285741, 285742), (285745, 285746), (285748, 285749),
    (285752, 285753), (285755, 285757), (285759, 285760), (285762, 285764), (285766, 285767),
    (285769, 285771), (285773, 285774), (285777, 285778), (285780, 285781), (285784, 285785),
    (285787, 285789), (285791, 285792), (285794, 285796), (285798, 285799), (285801, 285803),
    (285805, 285806), (285809, 285810), (285812, 285813), (285816, 285817), (285819, 285821),
    (285823, 285824), (285826, 285828), (285830, 285831), (285833, 285835), (285837, 285838),
    (285840, 285842), (285844, 285849), (285851, 285856), (285858, 285860), (285862, 285863),
    (285865, 285867), (285869, 285870), (285872, 285874), (285876, 285881), (285883, 285888),
    (285890, 285892), (285894, 285895), (285897, 285899), (285901, 285902), (285904, 285906),
    (285908, 285913), (285915, 285920), (285922, 285924), (285926, 285927), (285929, 285931),
    (285933, 285934), (285936, 285938), (285940, 285945), (285947, 285952), (285954, 285956),
    (285958, 285959), (285961, 285963), (285965, 285966), (285968, 285970), (285972, 285977),
    (285979, 285984), (285986, 285987), (285990, 285991), (285993, 285994), (285997, 285998),
    (286000, 286001), (286004, 286005), (286007, 286008), (286011, 286012), (286014, 286015),
    (286018, 286019), (286022, 286023), (286025, 286026), (286029, 286030), (286032, 286033),
    (286036, 286037), (286039, 286040), (286043, 286044), (286047, 286047), (286050, 286051),
    (286054, 286055), (286057, 286058), (286061, 286062), (286064, 286065), (286068, 286069),
    (286071, 286072), (286075, 286076), (286079, 286079), (286082, 286083), (286086, 286087),
    (286089, 286090), (286093, 286094), (286096, 286097), (286100, 286101), (286103, 286104),
    (286107, 286108), (286111, 286111), (286114, 286115), (286118, 286119), (286121, 286122),
    (286125, 286126), (286128, 286129), (286132, 286133), (286135, 286136), (286139, 286140),
    (286143, 286143), (286146, 286147), (286150, 286151), (286153, 286154), (286157, 286158),
    (286160, 286162), (286164, 286165), (286167, 286169), (286171, 287006), (287018, 287208),
    (320446, 327680), (327703, 331905), (334612, 334709),
)
SETTINGS_VIEWS = Profile(
    SCROLL_TILES.vendor,
    "6529792532eb3949784ad28d6509ec52a49bd31190b16cecc83164f803e54d18",
    "c1d2eebbd82c37f333997f62b75db350e305f6afee16dff2e2798aeb89b137a4",
    tuple(n for lo, hi in VIEWS_RANGES for n in range(lo, hi + 1)),
    SETTINGS_TIMING.parent,
    "d5d6c29ef6e11160ae64adb9643b75344264a1dcd1b531af7f938f1d754f0005")

LAYOUT_RANGES = (
    (0, 1), (262157, 262157), (266823, 285621), (285623, 285624), (285626, 285628),
    (285630, 285635), (285637, 285642), (285644, 285649), (285651, 285653), (285655, 285656),
    (285658, 285660), (285662, 285667), (285669, 285674), (285676, 285681), (285683, 285685),
    (285687, 285688), (285690, 285692), (285694, 285699), (285701, 285706), (285708, 285713),
    (285715, 285717), (285719, 285720), (285722, 285724), (285726, 285731), (285733, 285738),
    (285740, 285745), (285747, 285749), (285751, 285756), (285758, 285763), (285765, 285770),
    (285772, 285777), (285779, 285781), (285783, 285788), (285790, 285795), (285797, 285802),
    (285804, 285809), (285811, 285813), (285815, 285820), (285822, 285826), (285829, 285830),
    (285832, 285834), (285836, 285837), (285839, 285841), (285843, 285844), (285847, 285848),
    (285850, 285851), (285854, 285855), (285857, 285858), (285861, 285862), (285864, 285866),
    (285868, 285869), (285871, 285873), (285875, 285876), (285879, 285880), (285882, 285883),
    (285886, 285887), (285889, 285890), (285893, 285894), (285896, 285898), (285900, 285901),
    (285904, 285905), (285907, 285908), (285911, 285912), (285914, 285915), (285918, 285919),
    (285921, 285922), (285925, 285926), (285928, 285930), (285932, 285933), (285936, 285937),
    (285939, 285940), (285943, 285944), (285946, 285947), (285950, 285951), (285953, 285954),
    (285957, 285958), (285960, 285962), (285964, 285965), (285968, 285969), (285971, 285972),
    (285975, 285976), (285978, 285979), (285982, 285983), (285985, 285986), (285988, 285990),
    (285992, 285994), (285996, 285997), (285999, 286001), (286003, 286004), (286006, 286008),
    (286010, 286011), (286013, 286015), (286017, 286018), (286020, 286022), (286024, 286026),
    (286028, 286029), (286031, 286033), (286035, 286036), (286038, 286040), (286042, 286043),
    (286045, 286047), (286049, 286050), (286053, 286054), (286056, 286058), (286060, 286061),
    (286063, 286065), (286067, 286068), (286070, 286072), (286074, 286075), (286077, 286079),
    (286081, 286082), (286085, 286086), (286088, 286090), (286092, 286093), (286095, 286097),
    (286099, 286100), (286102, 286104), (286106, 286107), (286109, 286111), (286113, 286114),
    (286117, 286118), (286120, 286122), (286124, 286125), (286127, 286129), (286131, 286132),
    (286134, 286136), (286138, 286139), (286141, 286143), (286145, 286147), (286149, 286150),
    (286152, 286154), (286156, 286157), (286159, 286164), (286166, 287006), (287018, 287067),
    (287076, 287208), (320446, 320595), (320598, 323304), (323306, 323337), (323339, 323360),
    (323362, 323631), (323633, 323679), (323681, 323693), (323695, 323695), (323697, 325487),
    (325489, 327680), (327703, 331905), (334612, 334701),
)
SETTINGS_LAYOUT = Profile(
    SCROLL_TILES.vendor,
    "82d8c4ee882f8154e8cccf5609c1411c9e38e62ad1d66dd15f697e89475f38d8",
    "911f4218986235353e177c760db020824112475c7308d29f8873e68d3f1ec6eb",
    tuple(n for lo, hi in LAYOUT_RANGES for n in range(lo, hi + 1)),
    SETTINGS_TIMING.parent,
    "ddb788b9a26022f1eb3e9f865d0583359090e63668627f38530b1ba3c2651fbf")

DRIVERS = {
    SCROLL_TILES: "58cadc4d677d0b22dc4ccf2c709f3e33d75fb92cac7777f45d7ae380dfd2edad",
    STILL_ROWS: "4c91a95c1476b01f7672bd70aa3f3b162bdc683a355b242396abdbf82b30a4e5",
    COPY_RELEASE: "8b08fe633d52bd561024b7b63f55977e13f354c035f2ce6fd1b18d3e741327e7",
    BAR_BLEND: "88ada5867d4e3b57342d487d716186706f9528bc9a0ea57ad38f88578938f7d2",
    RESTORE: "b91e13ece81375a9d595f2e1cce46a301d18282eb30484316d877b8e4e6ef13d",
    FLAT_FADE: "75e0dcea331a474e3b13ac9b9fefd80ef51eba5aca784e0bde5ba7b034af7164",
    PARALLEL_FADE: "d5ec9da3e59c2b1cb68338c96c822360e9148933d9ec7863c1df05b6507ba82c",
    OPAQUE: "8d2837eae047c972f9121e87f8f0a39fce3a0d4d4ab1bf90df92d5fd03f10874",
    ROWS: "372a55e059c8ec2c6feed181c439358d30511b1775e396ad3dcd0db64cd056f1",
    TILES: "ca3111eb8d58cc7854f138d91247de3463688004262c449628bf5f9810c82ebb",
    LIFT: "e0def58f344993978cbda96e6db97a4452ae93ceaa851f68067559cfc07068b9",
    SHADE: "7566c917454b84239afc31665fc524bb927ea273742dab5101349558aa6ba615",
    BANDS: "fd3ace71549c723324ca46cb55a215a50c15456476f209a06c73dc5b4afe4558",
    SOLID: "0f41c883f150534b7bebd3c9b0312bde02ccd9053a23910e1f1d1af95cacffb5",
    DIRECT: "b749cfb5cce35a00de6178809fb7f77a9186f38020814805b1aed803ef07e86b",
    SCALE: "ba788f5a41b7061c64fe8ee2bc196660baed8f3770ba6c835856a387a917ff82",
}


def check(data, digest):
    if policy["digest"](data) != digest:
        raise ValueError("Unexpected VM input or output " + digest)


def pack(old, new, profile=MOTION):
    check(old, profile.parent.system if profile.system else profile.parent.vendor)
    check(new, profile.system or profile.vendor)
    if tuple(i for i in range(len(old) // B)
             if old[i*B:i*B+B] != new[i*B:i*B+B]) != profile.changes:
        raise ValueError("Unexpected changed image blocks")
    result = b"".join(new[i*B:i*B+B] for i in profile.changes)
    check(result, profile.delta)
    return result


def history_blocks(before):
    """Extend one existing init file in an isolated copy of the pinned vendor image."""
    src = before.read_bytes()
    check(src, BEFORE)
    path = "/etc/init/init.j72s.memory.rc"
    extra = Path(__file__).with_name("h4-history.rc").read_bytes().replace(b"\r\n", b"\n")
    with tempfile.TemporaryDirectory() as scratch:
        image = Path(scratch) / "vendor.img"
        image.write_bytes(src)

        def read_rc():
            return subprocess.check_output(["debugfs", "-R", "cat " + path, image])

        old = read_rc()
        check(old, "6e75922e5fc6540b70c2be9b99e627dcc44f858049ec02a6b62e60b6fbd2ef27")
        new = old + b"\n" + extra
        offset = HISTORY.changes[1] * B
        if len(new) > B or src[offset:offset+B] != old.ljust(B, b"\0"):
            raise ValueError("Unexpected vendor init file extent")
        with image.open("r+b") as f:
            f.seek(offset)
            f.write(new)
        subprocess.run(["debugfs", "-w", "-R", f"sif {path} size {len(new)}", image], check=True)
        if read_rc() != new:
            raise ValueError("Vendor init file did not round-trip")
        subprocess.run(["e2fsck", "-fn", image], check=True)
        return pack(src, image.read_bytes(), HISTORY)


def manifest(vendor, system=SYSTEM):
    return f"{system}  system.img\n{vendor}  vendor.img\n".encode()


def ramdisk(guest, profile=MOTION):
    check(guest, profile.parent.guest)
    raw = gzip.decompress(guest)
    if raw.count(manifest(profile.parent.vendor, profile.parent.system)) != 1:
        raise ValueError("Unexpected original image manifest")
    entry = policy["entry"]
    extra = (entry(1, "images.sha256", 0o100600, manifest(profile.vendor, profile.target_system))
             + entry(0, "TRAILER!!!", 0, b""))
    extra += bytes(-len(extra) % 512)
    # Pin the gzip OS byte for a reproducible stream across Python versions.
    trailer = bytearray(gzip.compress(extra, 6, mtime=0))
    trailer[9] = 3
    result = guest + trailer
    if gzip.decompress(result) != raw + extra:
        raise ValueError("Unexpected initramfs changes")
    check(result, profile.ramdisk)
    return result


def read_image(disk, offset, size, dest, *, pass_fds=()):
    spec = (f"driver=raw,offset={offset},size={size},file.driver=qcow2,"
            "file.file.driver=file,file.file.filename=" + str(disk).replace(",", ",,"))
    subprocess.run(["qemu-img", "convert", "--image-opts", spec, "-O", "raw", dest],
                   pass_fds=pass_fds, check=True)
    if dest.stat().st_size != size:
        raise ValueError("Short read from VM disk")


def verify(disk, profile=MOTION):
    # The Pi stores the overlays on SD. Keep the multi-GiB verification
    # scratch images in anonymous memory and close them before VM launch.
    with os.fdopen(os.memfd_create("stage"), "w+b") as outer:
        fds = (outer.fileno(),)
        stage = Path(f"/proc/self/fd/{outer.fileno()}")
        read_image(disk, OFFSET, 2 << 30, stage, pass_fds=fds)
        subprocess.run(["e2fsck", "-fn", stage], pass_fds=fds, check=True)
        for inode, expected in ((13, profile.target_system), (14, profile.vendor)):
            with os.fdopen(os.memfd_create("inner"), "w+b") as image:
                subprocess.run(["debugfs", "-R", f"cat <{inode}>", stage],
                               pass_fds=fds, stdout=image, check=True)
                image.seek(0)
                if hashlib.file_digest(image, "sha256").hexdigest() != expected:
                    raise ValueError(f"Readback mismatch on inode {inode}")
                if inode == 14 or profile.system:
                    fd = image.fileno()
                    subprocess.run(["e2fsck", "-fn", f"/proc/self/fd/{fd}"], pass_fds=[fd], check=True)


def probe_restore(disk, guest, composer, output):
    """Build a private 637 VM overlay with only the 686 composer swapped in."""
    profile = PROBE_RESTORE
    driver = composer.read_bytes()
    check(driver, DRIVERS[RESTORE])
    if not disk.is_file() or disk.stat().st_size != profile.parent.size:
        raise ValueError("Expected the diagnostic overlay")
    check(disk.read_bytes(), profile.parent.disk)
    check(guest, profile.parent.guest)
    edit = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        vendor = Path(folder) / "vendor.img"
        with os.fdopen(os.memfd_create("probe"), "w+b") as outer:
            fds = (outer.fileno(),)
            stage = Path(f"/proc/self/fd/{outer.fileno()}")
            read_image(disk.resolve(strict=True), OFFSET, 2 << 30, stage, pass_fds=fds)
            with vendor.open("xb") as stream:
                subprocess.run(["debugfs", "-R", "cat <14>", stage],
                               pass_fds=fds, stdout=stream, check=True)
        before = vendor.read_bytes()
        check(before, profile.parent.vendor)
        edit["update"](vendor, "/bin/hw/android.hardware.composer.hwc3-service.drm",
                       "hal_graphics_composer_default_exec",
                       "3c201abc7009f63d7705b746ff0a5fe2b3f58773c51d097205619443eeab8129",
                       lambda _: driver, mode="0755")
        blocks = pack(before, vendor.read_bytes(), profile)
    derive(disk, guest, blocks, output, profile)


def files_clusters(disk, blocks, profile=FILES):
    """Map blocks and allocate holes of inode 13 on a disposable, memory-only copy."""
    if profile not in (FILES, SETTINGS_TIMING, SETTINGS_IMAGE, SETTINGS_VIEWS, SETTINGS_LAYOUT):
        raise ValueError("Unexpected system profile")
    check(blocks, profile.delta)
    with os.fdopen(os.memfd_create("files"), "w+b") as outer:
        fds = (outer.fileno(),)
        path = Path(f"/proc/self/fd/{outer.fileno()}")
        read_image(disk, OFFSET, 2 << 30, path, pass_fds=fds)
        with mmap.mmap(outer.fileno(), 0) as buf:
            starts = range(0, len(buf), CLUSTER)
            before = [hashlib.sha256(buf[i:i+CLUSTER]).digest() for i in starts]
            # Preserve the existing inode, labels, and position of vendor.img.
            needed = range(334615, 336661) if profile is FILES else profile.changes
            commands = "set_current_time @1798420000\n" + "".join(
                f"bmap -a <13> {n}\n" for n in needed)
            proc = subprocess.run(["debugfs", "-w", "-f", "-", path], pass_fds=fds,
                                  input=commands.encode(), capture_output=True, check=True)
            allocated = [int(line) for line in proc.stdout.splitlines() if line.isdigit()]
            if (len(allocated) != len(needed) or len(set(allocated)) != len(needed)
                    or any(n <= 0 or n >= len(buf) // B for n in allocated)):
                raise ValueError("Unexpected block mapping in private VM system inode")
            if profile is FILES:
                if allocated != [FILES.outer_block(n) for n in needed]:
                    raise ValueError("Unexpected allocation in private VM system inode")
                allocated = [FILES.outer_block(n) for n in FILES.changes]
            for j, physical in enumerate(allocated):
                pos = physical * B
                buf[pos:pos+B] = blocks[j*B:j*B+B]
            # Include filesystem metadata in the overlay along with the new code.
            return {OFFSET+i: buf[i:i+CLUSTER] for i, old in zip(starts, before, strict=True)
                    if hashlib.sha256(buf[i:i+CLUSTER]).digest() != old}


def derive(disk, guest, blocks, out, profile=MOTION):
    disk = disk.resolve(strict=True)
    if not disk.is_file() or disk.stat().st_size != profile.parent.size:
        raise ValueError("Unexpected parent QCOW2 overlay size")
    check(disk.read_bytes(), profile.parent.disk)
    check(blocks, profile.delta)
    initrd = ramdisk(guest, profile)
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        tmp = Path(scratch).absolute()
        if profile in (FILES, SETTINGS_TIMING, SETTINGS_IMAGE, SETTINGS_VIEWS, SETTINGS_LAYOUT):
            changes = files_clusters(disk, blocks, profile)
        else:
            changes = {}
            for j, n in enumerate(profile.changes):
                pos = OFFSET + profile.outer_block(n) * B
                base = pos // CLUSTER * CLUSTER
                if base not in changes:
                    path = tmp / str(base)
                    read_image(disk, base, CLUSTER, path)
                    changes[base] = bytearray(path.read_bytes())
                changes[base][pos-base:pos-base+B] = blocks[j*B:j*B+B]
        # A sparse logical disk, never a physical block device.
        delta = tmp / "delta"
        with delta.open("xb") as f:
            f.truncate(120 << 30)
            for base, data in changes.items():
                if not any(data):
                    raise ValueError("An empty cluster would expose the backing image")
                f.seek(base)
                f.write(data)
        target = tmp / "disk1.qcow2"
        subprocess.run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", delta, target], check=True)
        subprocess.run(["qemu-img", "rebase", "-u", "-f", "qcow2", "-F", "qcow2",
                        "-b", disk, target], check=True)
        subprocess.run(["qemu-img", "check", target], check=True)
        verify(target, profile)
        target.rename(out / target.name)
    (out / "images.sha256").write_bytes(manifest(profile.vendor, profile.target_system))
    (out / "guest.gz").write_bytes(initrd)


def install_shift(source, output, profile=SHIFT):
    """Change app or compositor phase offsets on a pinned VM vendor image."""
    api = runpy.run_path(str(Path(__file__).with_name("h4-vm-pacing.py")))
    if profile not in (SHIFT, PHASE, LEAD, HEADROOM, RESERVE, *RESTORE_TIMING):
        raise ValueError("Unexpected phase profile")
    install_properties(source, output, profile, api)


def property_bytes(props, profile, offsets):
    if profile == RESERVE:
        timing = b"".join(f"{k}={v}\n".encode() for k, v in offsets["headroom"].items())
        suffix = b"".join(f"{k}={v}\n".encode() for k, v in HEAP_PROPS.items()) + timing
        original = props.removesuffix(suffix)
        if props == original or property_bytes(original, HEAP, offsets) + timing != props:
            raise ValueError("Expected original 697 heap and both phase offsets")
        return original + b"".join(f"{k}={v}\n".encode() for k, v in RESERVE_PROPS.items()) + timing
    if profile == HEADROOM:
        prior = b"".join(f"{k}={v}\n".encode() for k, v in offsets["sync"].items())
        heap = props.removesuffix(prior)
        if heap == props or property_bytes(heap, SYNC, offsets) != props:
            raise ValueError("Expected both original 693 offsets")
        return heap + b"".join(f"{k}={v}\n".encode() for k, v in offsets["headroom"].items())
    if profile in RESTORE_TIMING:
        suffix = b"".join(f"{k}={v}\n".encode() for k, v in HEAP_PROPS.items())
        original = props.removesuffix(suffix)
        if props == original or property_bytes(original, HEAP, offsets) != props:
            raise ValueError("Expected the original tablet heap settings")
        phases = offsets[RESTORE_TIMING[profile]]
        return props + b"".join(f"{k}={v}\n".encode() for k, v in phases.items())
    if profile in (HEAP, POOL):
        changes = HEAP_PROPS if profile == HEAP else POOL_PROPS
    elif profile in (SHIFT, PHASE, LEAD):
        changes = offsets["lead" if profile == LEAD else "shift"]
    else:
        raise ValueError("Unexpected property profile")
    # Android rejects this input property from vendor_init. Never inherit
    # it in these experiments or leave an ambiguous resampling test.
    if (not props.endswith(b"\n") or b"ro.input.resampling=" in props
            or any(name.encode() in props for values in (*offsets.values(), POOL_PROPS) for name in values)):
        raise ValueError("Unexpected base settings")
    return props + b"".join(f"{k}={v}\n".encode() for k, v in changes.items())


def install_properties(source, output, profile, api):
    tools = api["tools"]
    original = tools["verified"](source, 134217728, profile.parent.vendor)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "vendor.img"
        stage.write_bytes(original)
        props = tools["debug"](stage, "cat /build.prop")
        changed = property_bytes(props, profile, api["OFFSETS"])
        pin = "2ed6f3b7c1afe38f23787e4db22d36b46401f507b17dff9d171dd317c3710c3d"
        if profile in RESTORE_TIMING:
            pin = "a03ece622e291e92041146cf3835ff316552681f839147258086f5bbff91ee20"
        elif profile == RESERVE:
            pin = "c71a9e21f4c0208980d546938de262feedb8607e3f5ee5e8548696d5db2b5c8a"
        elif profile == HEADROOM:
            pin = "3d805907f2a50f1690ccfa6cf2c54a11ef96b3a61755d4e031f1efbda3160f82"
        tools["replace"](stage, "/build.prop", pin, changed,
                         b"object_r:vendor_file:s0", same_blocks=True)
        subprocess.run(["e2fsck", "-fn", stage], check=True, capture_output=True)
        check(stage.read_bytes(), profile.vendor)
        os.link(stage, output)


def install_reuse(source, mapper, output, profile=REUSE):
    """Apply the previously measured VM-only allocator to a private copy."""
    tool = runpy.run_path(str(Path(__file__).with_name("h4-vm-pacing.py")))
    edit = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
    pin = tool["MAPS"]["hold"][0] if profile == REUSE else HOME_MAPPERS[profile]
    data = tool["tools"]["verified"](mapper, 104960, pin)
    original = tool["tools"]["verified"](source, 134217728, profile.parent.vendor)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "vendor.img"
        stage.write_bytes(original)
        edit["update"](stage, "/lib64/libminigbm_gralloc.so", "same_process_hal_file",
                       "39004be8a1b4ae322118236a7a8a516f3048aea8956a9f106e7f1f807261c9a6",
                       lambda _: data, mode="0644")
        subprocess.run(["e2fsck", "-fn", stage], check=True, capture_output=True)
        check(stage.read_bytes(), profile.vendor)
        os.link(stage, output)


def install_direct(source, composer, output, profile=DIRECT):
    """Install a pinned driver into a private copy of the corresponding vendor."""
    edit = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
    original = source.read_bytes()
    base = FADE_ONLY.vendor if profile in (TILES, ROWS) else LAUNCH.vendor
    prior = DRIVERS[LIFT] if profile in (TILES, ROWS) else (
        "4a41211024d820647985171d1207c889027570268017aa205a201e952f0ab6be")
    if profile == OPAQUE:
        base, prior = ROWS.vendor, DRIVERS[ROWS]
    if profile in (PARALLEL_FADE, FLAT_FADE):
        base, prior = HEAP.vendor, DRIVERS[OPAQUE]
    if profile == RESTORE:
        base, prior = QUICK.vendor, DRIVERS[OPAQUE]
    if profile == BAR_BLEND:
        base, prior = SYNC.vendor, DRIVERS[RESTORE]
    if profile == SCROLL_TILES:
        base, prior = STILL_ROWS.vendor, DRIVERS[STILL_ROWS]
    if profile == STILL_ROWS:
        base, prior = COPY_RELEASE.vendor, DRIVERS[COPY_RELEASE]
    if profile == COPY_RELEASE:
        base, prior = HEADROOM.vendor, DRIVERS[BAR_BLEND]
    check(original, base)
    data = composer.read_bytes()
    check(data, DRIVERS[profile])
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "vendor.img"
        stage.write_bytes(original)
        del original
        check(stage.read_bytes(), base)
        edit["update"](stage, "/bin/hw/android.hardware.composer.hwc3-service.drm",
                       "hal_graphics_composer_default_exec",
                       prior,
                       lambda _: data, mode="0755")
        check(stage.read_bytes(), profile.vendor)
        os.link(stage, output)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode, args in (("pack", ("before", "after", "output")),
                       ("history", ("before", "output")),
                       ("derive", ("disk", "guest", "blocks", "output")),
                       ("probe-restore", ("disk", "guest", "composer", "output")),
                       ("install-direct", ("source", "composer", "output")),
                       ("install-reuse", ("source", "mapper", "output")),
                       ("install-heap", ("source", "output")),
                       ("install-pool", ("source", "output")),
                       ("install-shift", ("source", "output"))):
        command = commands.add_parser(mode)
        if mode in ("pack", "derive"):
            profiles = command.add_mutually_exclusive_group()
            for label, target in (("history", HISTORY), ("launch", LAUNCH), ("direct", DIRECT), ("scale", SCALE),
                                  ("solid", SOLID), ("grid", GRID), ("bands", BANDS), ("shade", SHADE),
                                  ("lift", LIFT), ("reuse", REUSE), ("shift", SHIFT),
                                  ("half", HALF), ("fade", FADE), ("fade-only", FADE_ONLY),
                                  ("tiles", TILES), ("rows", ROWS), ("press-trace", PRESS_TRACE),
                                  ("home-map", HOME_MAP), ("home-hold", HOME_HOLD),
                                  ("wall", WALL), ("plain", PLAIN), ("opaque", OPAQUE),
                                  ("phase", PHASE), ("lead", LEAD), ("heap", HEAP), ("pool", POOL),
                                  ("parallel-fade", PARALLEL_FADE), ("flat-fade", FLAT_FADE), ("restore", RESTORE),
                                  ("copy-release", COPY_RELEASE), ("still-rows", STILL_ROWS),
                                  ("scroll-tiles", SCROLL_TILES), ("settings-timing", SETTINGS_TIMING),
                                  ("settings-image", SETTINGS_IMAGE), ("settings-views", SETTINGS_VIEWS),
                                  ("settings-layout", SETTINGS_LAYOUT),
                                  ("bar-blend", BAR_BLEND), ("headroom", HEADROOM), ("reserve", RESERVE), ("files", FILES), ("quick", QUICK),
                                  *((name, key) for key, name in RESTORE_TIMING.items())):
                profiles.add_argument("--"+label, action="store_const", const=target, dest="profile")
        if mode == "install-shift":
            profiles = command.add_mutually_exclusive_group()
            command.set_defaults(profile=SHIFT)
            profiles.add_argument("--phase", dest="profile", action="store_const", const=PHASE)
            for target, name in RESTORE_TIMING.items():
                profiles.add_argument("--"+name, dest="profile", action="store_const", const=target)
            profiles.add_argument("--headroom", dest="profile", action="store_const", const=HEADROOM)
            profiles.add_argument("--reserve", dest="profile", action="store_const", const=RESERVE)
            profiles.add_argument("--lead", dest="profile", action="store_const", const=LEAD)
        if mode == "install-reuse":
            profiles = command.add_mutually_exclusive_group()
            command.set_defaults(profile=REUSE)
            for label, target in (("home-map", HOME_MAP), ("home-hold", HOME_HOLD)):
                profiles.add_argument("--"+label, action="store_const", const=target, dest="profile")
        if mode == "install-direct":
            profiles = command.add_mutually_exclusive_group()
            command.set_defaults(profile=DIRECT)
            for label, target in (("scale", SCALE), ("solid", SOLID), ("bands", BANDS), ("shade", SHADE),
                                  ("lift", LIFT), ("tiles", TILES), ("rows", ROWS), ("opaque", OPAQUE),
                                  ("parallel-fade", PARALLEL_FADE), ("flat-fade", FLAT_FADE), ("restore", RESTORE),
                                  ("bar-blend", BAR_BLEND), ("copy-release", COPY_RELEASE), ("still-rows", STILL_ROWS),
                                  ("scroll-tiles", SCROLL_TILES)):
                profiles.add_argument("--"+label, action="store_const", const=target, dest="profile")
        for arg in args:
            command.add_argument(arg, type=Path)
    ns = parser.parse_args()
    selected = getattr(ns, "profile", None) or MOTION
    if ns.mode == "probe-restore":
        probe_restore(ns.disk, ns.guest.read_bytes(), ns.composer, ns.output)
    elif ns.mode in ("install-heap", "install-pool"):
        api = runpy.run_path(str(Path(__file__).with_name("h4-vm-pacing.py")))
        install_properties(ns.source, ns.output, HEAP if ns.mode == "install-heap" else POOL, api)
    elif ns.mode == "install-shift":
        install_shift(ns.source, ns.output, selected)
    elif ns.mode == "install-reuse":
        install_reuse(ns.source, ns.mapper, ns.output, selected)
    elif ns.mode == "install-direct":
        install_direct(ns.source, ns.composer, ns.output, selected)
    elif ns.mode in ("pack", "history"):
        packed = (history_blocks(ns.before) if ns.mode == "history" else
                  pack(ns.before.read_bytes(), ns.after.read_bytes(), selected))
        with ns.output.open("xb") as stream:
            stream.write(packed)
    else:
        derive(ns.disk, ns.guest.read_bytes(), ns.blocks.read_bytes(), ns.output, selected)
