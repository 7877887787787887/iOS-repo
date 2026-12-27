/* Rebuild the J72t development Settings dex with the same early return as
 * the accompanying AOSP source change. Operates on the pinned local build. */
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction21t;
import com.android.tools.smali.dexlib2.iface.Method;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.rewriter.*;
import java.io.File;

public final class GuardHearingAid extends RewriterModule {
    private static final String TARGET = "Lcom/android/settings/accessibility/AccessibilitySettings;";
    private boolean found;

    @Override
    public Rewriter<Method> getMethodRewriter(Rewriters rewriters) {
        return m -> {
            if (!TARGET.equals(m.getDefiningClass()) || !m.getName().equals("onAttach")
                    || m.getParameters().size() != 1
                    || !m.getParameters().get(0).getType().equals("Landroid/content/Context;")) return m;
            var body = new MutableMethodImplementation(m.getImplementation());
            var ops = body.getInstructions();
            if (body.getRegisterCount() != 2 || ops.size() != 9 || !body.getTryBlocks().isEmpty()
                    || ops.get(4).getOpcode() != Opcode.CHECK_CAST
                    || ops.get(7).getOpcode() != Opcode.INVOKE_VIRTUAL
                    || ops.get(8).getOpcode() != Opcode.RETURN_VOID)
                throw new IllegalStateException("Unexpected onAttach shape");
            found = true;
            // v1 holds the nullable controller after the check-cast.
            body.addInstruction(5, new BuilderInstruction21t(Opcode.IF_EQZ, 1, body.newLabelForIndex(8)));
            return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(),
                    m.getReturnType(), m.getAccessFlags(), m.getAnnotations(),
                    m.getHiddenApiRestrictions(), body);
        };
    }

    public static void main(String[] args) throws Exception {
        var guard = new GuardHearingAid();
        var dex = DexFileFactory.loadDexFile(new File("classes.dex"), Opcodes.forApi(36));
        var changed = new DexRewriter(guard).getDexFileRewriter().rewrite(dex);
        DexFileFactory.writeDexFile("guarded.dex", changed);
        if (!guard.found) throw new IllegalStateException("Missing accessibility page");
    }
}
