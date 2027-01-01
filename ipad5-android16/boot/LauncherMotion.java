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
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableMethodReference;
import com.android.tools.smali.dexlib2.rewriter.*;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

class LauncherMotion {
    static final String MANAGER = "Lcom/android/launcher3/QuickstepTransitionManager;";
    static final String OPTIONS = "Landroid/app/ActivityOptions;";
    static final String LAUNCH = "getActivityLaunchOptions";

    static void require(boolean ok, String what) {
        if (!ok) throw new IllegalArgumentException(what);
    }

    static Map<String, MethodImplementation> find(DexFile dex) {
        var methods = new HashMap<String, MethodImplementation>();
        for (var c : dex.getClasses()) {
            if (!MANAGER.equals(c.getType())) continue;
            for (var m : c.getMethods()) {
                if (!LAUNCH.equals(m.getName())) continue;
                require(m.getParameterTypes().equals(List.of("Landroid/view/View;",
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

    static DexFile replace(DexFile dex, Map<String, MethodImplementation> methods) {
        return new DexRewriter(new RewriterModule() {
            @Override public Rewriter<Method> getMethodRewriter(Rewriters rewriters) {
                return m -> !MANAGER.equals(m.getDefiningClass()) || !methods.containsKey(m.getName())
                        ? m : new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(),
                            m.getReturnType(), m.getAccessFlags(), m.getAnnotations(),
                            m.getHiddenApiRestrictions(), methods.get(m.getName()));
            }
        }).getDexFileRewriter().rewrite(dex);
    }

    public static void main(String[] args) throws Exception {
        var source = DexFileFactory.loadDexFile("input.dex", null);
        var original = find(source);
        var changed = new HashMap<>(original);
        changed.replaceAll(LauncherMotion::change);
        DexFileFactory.writeDexFile("result.dex", replace(source, changed));
        var result = DexFileFactory.loadDexFile("result.dex", null);
        var launch = new MutableMethodImplementation(find(result).get(LAUNCH));
        require(call(launch, OPTIONS, "makeCustomAnimation") < call(launch, MANAGER, "createAppLaunchRunner"),
                "Missing normal launch option");
        DexFileFactory.writeDexFile("reference.dex", source);
        DexFileFactory.writeDexFile("restored.dex", replace(result, original));
        require(Files.mismatch(Path.of("reference.dex"), Path.of("restored.dex")) == -1
                && Files.mismatch(Path.of("reference.dex"), Path.of("result.dex")) != -1,
                "Unexpected Launcher3 changes");
    }
}
