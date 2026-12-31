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

    public static void main(String[] args) throws Exception {
        var ops = Opcodes.forApi(35);
        var dex = DexFileFactory.loadDexFile(new File(args[0]), ops);
        var classes = new ArrayList<ClassDef>();
        int edits = 0;
        for (ClassDef c : dex.getClasses()) {
            if (!AUDIO.equals(c.getType())) {
                classes.add(c);
                continue;
            }
            var methods = new ArrayList<Method>();
            for (Method m : c.getMethods()) {
                var next = update(m);
                if (next != m) ++edits;
                methods.add(next);
            }
            classes.add(new ImmutableClassDef(c.getType(), c.getAccessFlags(), c.getSuperclass(),
                    c.getInterfaces(), c.getSourceFile(), c.getAnnotations(), c.getFields(), methods));
        }
        if (edits != 1) throw new IllegalArgumentException("Expected one AudioService constructor");
        DexFileFactory.writeDexFile(args[1], new ImmutableDexFile(ops, classes));
    }
}
