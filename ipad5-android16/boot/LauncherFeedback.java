// Add early feedback for accepted icon presses in the pinned AOSP launcher.
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.DexFile;
import com.android.tools.smali.dexlib2.iface.Method;
import com.android.tools.smali.dexlib2.iface.MethodImplementation;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableMethodReference;
import com.android.tools.smali.dexlib2.rewriter.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

class LauncherFeedback {
    static final String VIEW = "Landroid/view/View;";
    static final String TOUCH = "Lcom/android/launcher3/BubbleTextView;->onTouchEvent(Landroid/view/MotionEvent;)Z";
    static final String PRESS = "Lcom/android/launcher3/icons/FastBitmapDrawable;->onStateChange([I)Z";

    static void require(boolean ok) {
        if (!ok) throw new IllegalArgumentException("Unexpected Canvas launcher implementation");
    }

    static MethodImplementation edit(String id, MethodImplementation source, boolean timing) {
        var body = new MutableMethodImplementation(source);
        var code = body.getInstructions();
        if (id.equals(TOUCH)) {
            // The existing if-eqz at address 18 branches on !shouldIgnoreTouchDown.
            // Every other action still falls through to the original listener.
            require(source.getRegisterCount() == 4 && code.get(9).getOpcode() == Opcode.IF_EQZ
                    && code.get(9).getLocation().getCodeAddress() == 18
                    && code.get(12).getLocation().getCodeAddress() == 22);
            var resume = body.newLabelForIndex(12);
            int i = 12;
            for (String name : List.of("isEnabled", "isClickable")) {
                var test = new ImmutableMethodReference(VIEW, name, List.of(), "Z");
                body.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 1, 2, 0, 0, 0, 0, test));
                body.addInstruction(i++, new BuilderInstruction11x(Opcode.MOVE_RESULT, 0));
                body.addInstruction(i++, new BuilderInstruction21t(Opcode.IF_EQZ, 0, resume));
            }
            if (timing) {
                var trace = new ImmutableMethodReference("Lorg/j72t/home/TabletHeader;", "tracePress",
                        List.of(VIEW, "Landroid/view/MotionEvent;"), "V");
                body.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_STATIC, 2, 2, 3, 0, 0, 0, trace));
            }
            body.addInstruction(i++, new BuilderInstruction11n(Opcode.CONST_4, 0, 1));
            var feedback = new ImmutableMethodReference(VIEW, "setPressed", List.of("Z"), "V");
            body.addInstruction(i, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 2, 2, 0, 0, 0, 0, feedback));
            body.replaceInstruction(9, new BuilderInstruction21t(Opcode.IF_EQZ, 0, body.newLabelForIndex(12)));
        } else {
            require(id.equals(PRESS) && source.getRegisterCount() == 10);
            // Reuse the existing scale setter and invalidation on press. Release and
            // hover still run the ordinary animator, with a shorter release duration.
            var direct = body.newLabelForAddress(121);
            int start = body.newLabelForAddress(67).getLocation().getIndex();
            int duration = body.newLabelForAddress(89).getLocation().getIndex();
            require(code.get(start).getOpcode() == Opcode.INVOKE_VIRTUAL
                    && code.get(duration).getOpcode() == Opcode.CONST_16
                    && direct.getLocation().getInstruction().getOpcode() == Opcode.IPUT);
            body.replaceInstruction(duration, new BuilderInstruction21s(Opcode.CONST_16, 3, 100));
            body.addInstruction(start, new BuilderInstruction21t(Opcode.IF_NEZ, 9, direct));
        }
        return body;
    }

    static DexFile replace(DexFile dex, Map<String, MethodImplementation> methods) {
        return new DexRewriter(new RewriterModule() {
            @Override public Rewriter<Method> getMethodRewriter(Rewriters rewriters) {
                return m -> !methods.containsKey(m.toString()) ? m :
                    new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(), m.getReturnType(),
                        m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), methods.get(m.toString()));
            }
        }).getDexFileRewriter().rewrite(dex);
    }

    public static void main(String[] args) throws Exception {
        var original = DexFileFactory.loadDexFile("input.dex", null);
        var before = new HashMap<String, MethodImplementation>();
        for (var c : original.getClasses()) for (var m : c.getMethods()) {
            if (m.toString().equals(TOUCH) || m.toString().equals(PRESS))
                require(before.put(m.toString(), m.getImplementation()) == null);
        }
        require(before.size() == 2);
        var after = new HashMap<>(before);
        boolean timing = Arrays.equals(args, new String[]{"--vm-timing"});
        require(timing || args.length == 0);
        after.replaceAll((id, body) -> edit(id, body, timing));
        DexFileFactory.writeDexFile("result.dex", replace(original, after));
        var result = DexFileFactory.loadDexFile("result.dex", null);
        DexFileFactory.writeDexFile("reference.dex", original);
        DexFileFactory.writeDexFile("restored.dex", replace(result, before));
        require(Files.mismatch(Path.of("reference.dex"), Path.of("restored.dex")) == -1
                && Files.mismatch(Path.of("result.dex"), Path.of("restored.dex")) != -1);
    }
}
