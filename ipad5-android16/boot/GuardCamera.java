// Apply the zero-camera source guard to the pinned H4 Camera2 DEX.
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.*;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.formats.Instruction35c;
import com.android.tools.smali.dexlib2.iface.reference.MethodReference;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import java.io.File;
import java.util.ArrayList;
import java.util.List;

public final class GuardCamera {
    static final String CONTROLLER = "Lcom/android/camera/app/CameraController;";
    static final String TOAST = "Landroid/widget/Toast;";
    static final String STRING = "Ljava/lang/String;";

    static Method guard(Method m) {
        var impl = new MutableMethodImplementation(m.getImplementation());
        var code = impl.getInstructions();
        int i = 0;
        while (code.get(i).getLocation().getCodeAddress() < 0xf9) i++;
        if (impl.getRegisterCount() != 13 || code.get(i).getOpcode() != Opcode.GOTO
                || code.get(i).getLocation().getCodeAddress() != 0xf9
                || !(code.get(i-1) instanceof Instruction35c call)
                || call.getOpcode() != Opcode.INVOKE_VIRTUAL || call.getRegisterC() != 0
                || !(call.getReference() instanceof MethodReference ref)
                || !ref.getDefiningClass().equals(CONTROLLER)
                || !ref.getName().equals("setCameraExceptionHandler"))
            throw new IllegalArgumentException("Unexpected CameraActivity layout");
        // v11 = this, v0 = controller. The existing goto ends at new-instance v0.
        Label normal = impl.newLabelForIndex(i);
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 1, 0,0,0,0,0,
                new ImmutableMethodReference(CONTROLLER, "getNumberOfCameras", List.of(), "I")));
        impl.addInstruction(i++, new BuilderInstruction11x(Opcode.MOVE_RESULT, 0));
        impl.addInstruction(i++, new BuilderInstruction21t(Opcode.IF_NEZ, 0, normal));
        impl.addInstruction(i++, new BuilderInstruction31i(Opcode.CONST, 2, 0x7f0f005a));
        // v0 is zero here, which is Toast.LENGTH_SHORT.
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_STATIC, 3, 11,2,0,0,0,
                new ImmutableMethodReference(TOAST, "makeText", List.of("Landroid/content/Context;", "I", "I"), TOAST)));
        impl.addInstruction(i++, new BuilderInstruction11x(Opcode.MOVE_RESULT_OBJECT, 0));
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 1, 0,0,0,0,0,
                new ImmutableMethodReference(TOAST, "show", List.of(), "V")));
        impl.addInstruction(i++, new BuilderInstruction21c(Opcode.CONST_STRING, 0, new ImmutableStringReference("J72Camera")));
        impl.addInstruction(i++, new BuilderInstruction21c(Opcode.CONST_STRING, 2, new ImmutableStringReference("no camera devices")));
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_STATIC, 2, 0,2,0,0,0,
                new ImmutableMethodReference("Landroid/util/Log;", "i", List.of(STRING, STRING), "I")));
        impl.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 1, 11,0,0,0,0,
                new ImmutableMethodReference("Landroid/app/Activity;", "finish", List.of(), "V")));
        impl.addInstruction(i, new BuilderInstruction10x(Opcode.RETURN_VOID));
        return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(), m.getReturnType(),
                m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), impl);
    }

    // H4 can deliver the boot broadcast when the Camera process starts.
    // Leave the manifest's launcher alias in place on this VM for retries.
    static Method keepAlias(Method m) {
        var impl = new MutableMethodImplementation(m.getImplementation());
        var code = impl.getInstructions();
        int i = 0;
        while (code.get(i).getLocation().getCodeAddress() < 8) i++;
        if (code.get(i).getLocation().getCodeAddress() != 8
                || !(code.get(i) instanceof BuilderInstruction11n state)
                || state.getOpcode() != Opcode.CONST_4 || state.getRegisterA() != 5
                || state.getNarrowLiteral() != 2)
            throw new IllegalArgumentException("Unexpected camera launcher receiver");
        impl.replaceInstruction(i, new BuilderInstruction10x(Opcode.RETURN_VOID));
        return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(), m.getReturnType(),
                m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), impl);
    }

    public static void main(String[] args) throws Exception {
        var ops = Opcodes.forApi(35);
        var dex = DexFileFactory.loadDexFile(new File(args[0]), ops);
        var classes = new ArrayList<ClassDef>();
        int edits = 0;
        for (ClassDef c : dex.getClasses()) {
            boolean activity = c.getType().equals("Lcom/android/camera/CameraActivity;");
            boolean receiver = c.getType().equals("Lcom/android/camera/SetActivitiesCameraReceiver;");
            if (!activity && !receiver) {
                classes.add(c);
                continue;
            }
            var methods = new ArrayList<Method>();
            for (Method m : c.getMethods()) {
                if (activity && m.getName().equals("onCreateTasks")) {
                    m = guard(m);
                    edits++;
                } else if (receiver && m.getName().equals("onReceive")) {
                    m = keepAlias(m);
                    edits++;
                }
                methods.add(m);
            }
            classes.add(new ImmutableClassDef(c.getType(), c.getAccessFlags(), c.getSuperclass(),
                    c.getInterfaces(), c.getSourceFile(), c.getAnnotations(), c.getFields(), methods));
        }
        if (edits != 2) throw new IllegalArgumentException("Wrong Camera2");
        DexFileFactory.writeDexFile(args[1], new ImmutableDexFile(ops, classes));
    }
}
