// Apply the J72t VM motion changes to the pinned, styled AOSP Quickstep build.
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.Opcode;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.*;
import com.android.tools.smali.dexlib2.iface.DexFile;
import com.android.tools.smali.dexlib2.iface.Method;
import com.android.tools.smali.dexlib2.iface.MethodImplementation;
import com.android.tools.smali.dexlib2.iface.instruction.ReferenceInstruction;
import com.android.tools.smali.dexlib2.iface.reference.FieldReference;
import com.android.tools.smali.dexlib2.iface.reference.MethodReference;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableFieldReference;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableMethodReference;
import com.android.tools.smali.dexlib2.rewriter.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

class LauncherMotion {
    static final String MANAGER = "Lcom/android/launcher3/QuickstepTransitionManager;";
    static final String OPTIONS = "Landroid/app/ActivityOptions;";
    static final String LAUNCH = "getActivityLaunchOptions";
    static final String RUNNER = "Lcom/android/launcher3/QuickstepTransitionManager$WallpaperOpenLauncherAnimationRunner;";
    static final String RESULT = "Lcom/android/launcher3/LauncherAnimationRunner$AnimationResult;";
    static final String TARGET = "Landroid/view/RemoteAnimationTarget;";
    static final String CONFIG = "Landroid/app/WindowConfiguration;";

    static boolean matches(Method m, boolean home) {
        if (!home) return MANAGER.equals(m.getDefiningClass()) && LAUNCH.equals(m.getName());
        return RUNNER.equals(m.getDefiningClass()) && "onAnimationStart".equals(m.getName())
                && m.getParameterTypes().equals(List.of("I", "["+TARGET, "["+TARGET, "["+TARGET, RESULT))
                && "V".equals(m.getReturnType());
    }

    static void require(boolean ok, String what) {
        if (!ok) throw new IllegalArgumentException(what);
    }

    static Map<String, MethodImplementation> find(DexFile dex, boolean home) {
        var methods = new HashMap<String, MethodImplementation>();
        for (var c : dex.getClasses()) {
            if (!(home ? RUNNER : MANAGER).equals(c.getType())) continue;
            for (var m : c.getMethods()) {
                if (!matches(m, home)) continue;
                require(home || m.getParameterTypes().equals(List.of("Landroid/view/View;",
                            "Lcom/android/launcher3/model/data/ItemInfo;"))
                        && m.getReturnType().equals("Lcom/android/launcher3/util/ActivityOptionsWrapper;"),
                        "Unexpected Quickstep signature");
                require(m.getImplementation() != null &&
                        methods.put(m.getName(), m.getImplementation()) == null, "Ambiguous method");
            }
        }
        require(methods.size() == 1, "Missing Quickstep method");
        return methods;
    }

    static int call(MutableMethodImplementation body, String owner, String name) {
        int index = -1;
        var code = body.getInstructions();
        for (int i = 0; i < code.size(); ++i) {
            if (code.get(i) instanceof ReferenceInstruction ins &&
                    ins.getReference() instanceof MethodReference method &&
                    owner.equals(method.getDefiningClass()) && name.equals(method.getName())) {
                require(index < 0, "Repeated " + name);
                index = i;
            }
        }
        require(index >= 0, "Missing " + name);
        return index;
    }

    static MethodImplementation change(String name, MethodImplementation original) {
        var body = new MutableMethodImplementation(original);
        require(name.equals(LAUNCH), "Unexpected Quickstep method");
        int first = call(body, MANAGER, "createAppLaunchRunner");
        int after = call(body, OPTIONS, "makeRemoteAnimation") + 2;
        var code = body.getInstructions();
        require(body.getRegisterCount() == 13 && call(body, MANAGER, "isLaunchingFromRecents") == 1
                && code.get(first).getLocation().getCodeAddress() == 0x24
                && code.get(after).getLocation().getCodeAddress() == 0x4f, "Unexpected launch layout");
        var launcher = (FieldReference) ((ReferenceInstruction) code.get(after)).getReference();
        require(launcher.getName().equals("mLauncher") && launcher.getDefiningClass().equals(MANAGER),
                "Unexpected launcher field");
        var recents = body.newLabelForIndex(first);
        var callbacks = body.newLabelForIndex(after);
        var custom = new ImmutableMethodReference(OPTIONS, "makeCustomAnimation",
                List.of("Landroid/content/Context;", "I", "I"), OPTIONS);
        // v0 is fromRecents. On a normal launch use the platform's zero-animation
        // option and join the original finish, abort, launch cookie and taskbar path.
        body.addInstruction(first++, new BuilderInstruction21t(Opcode.IF_NEZ, 0, recents));
        body.addInstruction(first++, new BuilderInstruction22c(Opcode.IGET_OBJECT, 2, 10, launcher));
        body.addInstruction(first++, new BuilderInstruction11n(Opcode.CONST_4, 3, 0));
        body.addInstruction(first++, new BuilderInstruction35c(Opcode.INVOKE_STATIC,
                3, 2, 3, 3, 0, 0, custom));
        body.addInstruction(first++, new BuilderInstruction11x(Opcode.MOVE_RESULT_OBJECT, 11));
        body.addInstruction(first, new BuilderInstruction20t(Opcode.GOTO_16, callbacks));
        return body;
    }

    static MethodImplementation homeReturn(String name, MethodImplementation original) {
        var body = new MutableMethodImplementation(original);
        var code = body.getInstructions();
        int start = body.newLabelForAddress(0x52).getLocation().getIndex();
        var regular = body.newLabelForIndex(start);
        int clear = call(body, "Lcom/android/launcher3/BaseActivity;", "clearForceInvisibleFlag");
        int result = call(body, RESULT, "setAnimation");
        int split = call(body, "Lcom/android/quickstep/TaskViewUtils;", "createSplitAuxiliarySurfacesAnimator");
        require(body.getRegisterCount() == 15 && name.equals("onAnimationStart")
                && code.get(start).getOpcode() == Opcode.NEW_INSTANCE
                && code.get(clear).getLocation().getCodeAddress() == 0x86
                && code.get(result).getLocation().getCodeAddress() == 0x20
                && code.get(split).getLocation().getCodeAddress() == 0x7d, "Unexpected return layout");
        var outer = (FieldReference) ((ReferenceInstruction) code.get(clear-3)).getReference();
        var launcher = (FieldReference) ((ReferenceInstruction) code.get(clear-2)).getReference();
        require(outer.getName().equals("this$0") && outer.getType().equals(MANAGER)
                && launcher.getName().equals("mLauncher"), "Unexpected launcher fields");
        var hide = (MethodReference) ((ReferenceInstruction) code.get(clear)).getReference();
        var finish = (MethodReference) ((ReferenceInstruction) code.get(result)).getReference();
        var auxiliary = (MethodReference) ((ReferenceInstruction) code.get(split)).getReference();
        var config = new ImmutableFieldReference(TARGET, "windowConfiguration", CONFIG);
        var mode = new ImmutableMethodReference(CONFIG, "getWindowingMode", List.of(), "I");
        // v1 holds the rotation change. v9 is this, v11 and v13 are the app
        // and auxiliary targets, and v14 is the original AnimationResult.
        int i = start;
        body.addInstruction(i++, new BuilderInstruction21t(Opcode.IF_NEZ, 1, regular));
        body.addInstruction(i++, new BuilderInstruction12x(Opcode.ARRAY_LENGTH, 0, 11));
        body.addInstruction(i++, new BuilderInstruction11n(Opcode.CONST_4, 2, 2));
        body.addInstruction(i++, new BuilderInstruction22t(Opcode.IF_NE, 0, 2, regular));
        body.addInstruction(i++, new BuilderInstruction11n(Opcode.CONST_4, 2, 1));
        for (int k = 0; k < 2; k++) {
            body.addInstruction(i++, new BuilderInstruction11n(Opcode.CONST_4, 3, k));
            body.addInstruction(i++, new BuilderInstruction23x(Opcode.AGET_OBJECT, 0, 11, 3));
            body.addInstruction(i++, new BuilderInstruction22c(Opcode.IGET_OBJECT, 0, 0, config));
            body.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 1, 0, 0, 0, 0, 0, mode));
            body.addInstruction(i++, new BuilderInstruction11x(Opcode.MOVE_RESULT, 0));
            body.addInstruction(i++, new BuilderInstruction22t(Opcode.IF_NE, 0, 2, regular));
        }
        body.addInstruction(i++, new BuilderInstruction11n(Opcode.CONST_4, 0, 0));
        body.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_STATIC, 3, 13, 0, 0, 0, 0, auxiliary));
        body.addInstruction(i++, new BuilderInstruction22c(Opcode.IGET_OBJECT, 2, 9, outer));
        body.addInstruction(i++, new BuilderInstruction22c(Opcode.IGET_OBJECT, 2, 2, launcher));
        body.addInstruction(i++, new BuilderInstruction21s(Opcode.CONST_16, 3, 15));
        body.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 2, 2, 3, 0, 0, 0, hide));
        body.addInstruction(i++, new BuilderInstruction35c(Opcode.INVOKE_VIRTUAL, 3, 14, 0, 2, 0, 0, finish));
        body.addInstruction(i, new BuilderInstruction10x(Opcode.RETURN_VOID));
        return body;
    }

    static DexFile replace(DexFile dex, Map<String, MethodImplementation> methods, boolean home) {
        return new DexRewriter(new RewriterModule() {
            @Override public Rewriter<Method> getMethodRewriter(Rewriters rewriters) {
                return m -> !matches(m, home)
                        ? m : new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(),
                            m.getReturnType(), m.getAccessFlags(), m.getAnnotations(),
                            m.getHiddenApiRestrictions(), methods.get(m.getName()));
            }
        }).getDexFileRewriter().rewrite(dex);
    }

    public static void main(String[] args) throws Exception {
        var source = DexFileFactory.loadDexFile("input.dex", null);
        boolean home = args.length == 1 && args[0].equals("--home");
        require(home || args.length == 0, "Expected optional --home");
        var original = find(source, home);
        var changed = new HashMap<>(original);
        if (home) changed.replaceAll(LauncherMotion::homeReturn);
        else changed.replaceAll(LauncherMotion::change);
        DexFileFactory.writeDexFile("result.dex", replace(source, changed, home));
        var result = DexFileFactory.loadDexFile("result.dex", null);
        var launch = new MutableMethodImplementation(find(result, false).get(LAUNCH));
        require(call(launch, OPTIONS, "makeCustomAnimation") < call(launch, MANAGER, "createAppLaunchRunner"),
                "Missing normal launch option");
        DexFileFactory.writeDexFile("reference.dex", source);
        DexFileFactory.writeDexFile("restored.dex", replace(result, original, home));
        require(Files.mismatch(Path.of("reference.dex"), Path.of("restored.dex")) == -1
                && Files.mismatch(Path.of("reference.dex"), Path.of("result.dex")) != -1,
                "Unexpected Launcher3 changes");
    }
}
