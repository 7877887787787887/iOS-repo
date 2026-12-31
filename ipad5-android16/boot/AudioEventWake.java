// Apply the J72t audio startup change to the pinned Android 16 VM services DEX.
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.formats.Instruction35c;
import com.android.tools.smali.dexlib2.iface.instruction.formats.Instruction21c;
import com.android.tools.smali.dexlib2.iface.reference.StringReference;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import java.io.File;
import java.util.ArrayList;
import java.util.List;

public final class AudioEventWake {
    private static final String AUDIO = "Lcom/android/server/audio/AudioService;";
    private static final String POWER = "Landroid/os/PowerManager;";
    private static final String LOCK = "Landroid/os/PowerManager$WakeLock;";
    private static final String STR = "Ljava/lang/String;";

    private static Method update(Method m) {
        if (!m.getName().equals("<init>")) return m;
        var impl = new MutableMethodImplementation(m.getImplementation());
        var code = impl.getInstructions();
        var old = new ImmutableMethodReference(POWER, "newWakeLock", List.of("I", STR), LOCK);
        for (int i = 1; i < code.size(); ++i) {
            if (code.get(i).getLocation().getCodeAddress() != 0x2df
                    || !(code.get(i) instanceof Instruction35c call)
                    || !old.equals(call.getReference())) continue;
            if (call.getOpcode() != Opcode.INVOKE_VIRTUAL || call.getRegisterCount() != 3
                    || call.getRegisterC() != 0 || call.getRegisterD() != 12 || call.getRegisterE() != 4
                    || !(code.get(i - 1) instanceof Instruction21c label)
                    || label.getRegisterA() != 4 || !(label.getReference() instanceof StringReference name)
                    || !"handleAudioEvent".equals(name.getString()))
                throw new IllegalArgumentException("Unexpected audio event lock");
            // v5 is dead through the next move-result v5 at 0x2fe in this image.
            impl.replaceInstruction(i, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 4,
                    0, 12, 4, 5, 0, new ImmutableMethodReference(POWER,
                    "newWakeLock", List.of("I", STR, "I"), LOCK)));
            impl.addInstruction(i, new BuilderInstruction11n(Opcode.CONST_4, 5, -1));
            return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(),
                    m.getReturnType(), m.getAccessFlags(), m.getAnnotations(),
                    m.getHiddenApiRestrictions(), impl);
        }
        return m;
    }

    // ActivityManager already skips early DropBox submissions when the manager
    // is null. Avoid reporting a missing service through that same service.
    private static Method guard(Method m) {
        if (!"addErrorToDropBox".equals(m.getName())) return m;
        var impl = new MutableMethodImplementation(m.getImplementation());
        var code = impl.getInstructions();
        if (!"V".equals(m.getReturnType()) || m.getParameters().size() != 14
                || impl.getRegisterCount() != 36
                || code.stream().mapToInt(x -> x.getCodeUnits()).sum() != 506
                || code.get(0).getOpcode() != Opcode.MOVE_OBJECT_FROM16)
            throw new IllegalArgumentException("Unexpected ActivityManager error handler");
        var original = impl.newLabelForIndex(0);
        var check = new ImmutableMethodReference("Landroid/os/ServiceManager;", "checkService",
                List.of(STR), "Landroid/os/IBinder;");
        var warn = new ImmutableMethodReference("Landroid/util/Slog;", "w", List.of(STR, STR), "I");
        int i = 0;
        impl.addInstruction(i++, new BuilderInstruction31c(Opcode.CONST_STRING_JUMBO, 0,
                new ImmutableStringReference("dropbox")));
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_STATIC, 1, 0, 0, 0, 0, 0, check));
        impl.addInstruction(i++, new BuilderInstruction11x(Opcode.MOVE_RESULT_OBJECT, 0));
        impl.addInstruction(i++, new BuilderInstruction21t(Opcode.IF_NEZ, 0, original));
        impl.addInstruction(i++, new BuilderInstruction31c(Opcode.CONST_STRING_JUMBO, 0,
                new ImmutableStringReference("ActivityManager")));
        impl.addInstruction(i++, new BuilderInstruction31c(Opcode.CONST_STRING_JUMBO, 1,
                new ImmutableStringReference("J72VM DropBox pending publication")));
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_STATIC, 2, 0, 1, 0, 0, 0, warn));
        impl.addInstruction(i++, new BuilderInstruction10x(Opcode.RETURN_VOID));
        if (original.getLocation().getIndex() != i)
            throw new IllegalArgumentException("Invalid readiness branch");
        return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(),
                m.getReturnType(), m.getAccessFlags(), m.getAnnotations(),
                m.getHiddenApiRestrictions(), impl);
    }

    public static void main(String[] args) throws Exception {
        boolean ready = args.length == 3 && "--dropbox".equals(args[2]);
        if (args.length != 2 && !ready) throw new IllegalArgumentException("Expected IN OUT [--dropbox]");
        int guards = 0;
        var ops = Opcodes.forApi(35);
        var dex = DexFileFactory.loadDexFile(new File(args[0]), ops);
        var classes = new ArrayList<ClassDef>();
        int edits = 0;
        for (ClassDef c : dex.getClasses()) {
            boolean am = ready && "Lcom/android/server/am/ActivityManagerService;".equals(c.getType());
            if (!am && !AUDIO.equals(c.getType())) {
                classes.add(c);
                continue;
            }
            var methods = new ArrayList<Method>();
            for (Method m : c.getMethods()) {
                var next = am ? guard(m) : update(m);
                if (next != m) {
                    if (am) ++guards;
                    else ++edits;
                }
                methods.add(next);
            }
            classes.add(new ImmutableClassDef(c.getType(), c.getAccessFlags(), c.getSuperclass(),
                    c.getInterfaces(), c.getSourceFile(), c.getAnnotations(), c.getFields(), methods));
        }
        if (guards != (ready ? 1 : 0)) throw new IllegalArgumentException("Expected one readiness guard");
        if (edits != 1) throw new IllegalArgumentException("Expected one AudioService constructor");
        DexFileFactory.writeDexFile(args[1], new ImmutableDexFile(ops, classes));
    }
}
