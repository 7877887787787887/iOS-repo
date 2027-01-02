/* Timing probes for the pinned J72t AOSP development Settings package.
 * No arguments, screen contents, accounts or preferences enter the log. */
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction35c;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.instruction.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import com.android.tools.smali.dexlib2.writer.io.FileDataStore;
import java.io.File;
import java.util.*;

public final class SettingsTiming {
    static final String ROOT = "Lcom/android/settings/";
    static final String PROBE = ROOT + "homepage/J72Timing;";
    static final Map<String, List<String>> sites = Map.of(
            ROOT+"homepage/SettingsHomepageActivity;", List.of("onCreate", "onStart",
                    "initHomepageContainer", "initSearchBarView", "initSplitPairRules",
                    "showSuggestionFragment", "updateHomepageBackground", "updateSplitLayout"),
            ROOT+"homepage/TopLevelSettings;", List.of("onAttach", "onCreate", "onCreatePreferences",
                    "onStart", "onCreateRecyclerView", "onCreateAdapter"),
            ROOT+"dashboard/DashboardFragment;", List.of("onAttach", "onCreate", "onCreatePreferences",
                    "onViewCreated", "onStart", "onResume", "refreshAllPreferences", "displayResourceTiles",
                    "refreshDashboardTiles", "checkUiBlocker", "updatePreferenceStates",
                    "updatePreferenceVisibility", "displayResourceTilesToScreen"));
    static final List<Method> markers = new ArrayList<>();
    static final Set<String> visited = new HashSet<>();
    static final ImmutableMethodReference log = new ImmutableMethodReference("Landroid/util/Log;",
            "i", List.of("Ljava/lang/String;", "Ljava/lang/String;"), "I");

    static ImmutableMethodReference marker(String label) {
        String name = "mark"+markers.size();
        var code = new ImmutableMethodImplementation(2, List.of(
            new ImmutableInstruction21c(Opcode.CONST_STRING, 0, new ImmutableStringReference("J72Settings")),
            new ImmutableInstruction21c(Opcode.CONST_STRING, 1, new ImmutableStringReference(label)),
            new ImmutableInstruction35c(Opcode.INVOKE_STATIC, 2, 0, 1, 0, 0, 0, log),
            new ImmutableInstruction10x(Opcode.RETURN_VOID)), List.of(), List.of());
        markers.add(new ImmutableMethod(PROBE, name, List.of(), "V", 9, Set.of(), Set.of(), code));
        return new ImmutableMethodReference(PROBE, name, List.of(), "V");
    }

    static BuilderInstruction35c call(ImmutableMethodReference target) {
        return new BuilderInstruction35c(Opcode.INVOKE_STATIC, 0, 0, 0, 0, 0, 0, target);
    }

    static Method trace(Method m) {
        String owner = m.getDefiningClass();
        if (!sites.get(owner).contains(m.getName())) return m;
        String id = owner.substring(owner.lastIndexOf('/')+1, owner.length()-1)+"."+m.getName();
        if (!visited.add(id)) throw new IllegalStateException("Ambiguous method "+id);
        var body = new MutableMethodImplementation(m.getImplementation());
        var end = marker("end "+id);
        int exits = 0;
        for (int i=body.getInstructions().size()-1; i>=0; i--) {
            var op = body.getInstructions().get(i);
            if (op.getOpcode() == Opcode.RETURN_VOID || op.getOpcode() == Opcode.RETURN_OBJECT
                    || op.getOpcode() == Opcode.RETURN || op.getOpcode() == Opcode.RETURN_WIDE) {
                // Keep branch targets on the exit marker, even for a shared return.
                body.replaceInstruction(i, call(end));
                body.addInstruction(i+1, op);
                exits++;
            }
        }
        if (exits == 0) throw new IllegalStateException("Missing return "+id);
        body.addInstruction(0, call(marker("begin "+id)));
        return new ImmutableMethod(owner, m.getName(), m.getParameters(), m.getReturnType(),
                m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), body);
    }

    public static void main(String[] args) throws Exception {
        var ops = Opcodes.forApi(36);
        var dex = DexFileFactory.loadDexFile(new File(args[0]), ops);
        var out = new DexPool(ops);
        for (ClassDef c : dex.getClasses()) {
            if (!sites.containsKey(c.getType())) { out.internClass(c); continue; }
            var methods = new ArrayList<Method>();
            for (Method m : c.getMethods()) methods.add(trace(m));
            out.internClass(new ImmutableClassDef(c.getType(), c.getAccessFlags(), c.getSuperclass(),
                    c.getInterfaces(), c.getSourceFile(), c.getAnnotations(), c.getFields(), methods));
        }
        for (var item : sites.entrySet()) {
            String name = item.getKey();
            String tag = name.substring(name.lastIndexOf('/')+1, name.length()-1);
            for (String method : item.getValue()) {
                if (!visited.contains(tag+"."+method)) throw new IllegalStateException("Missing "+method);
            }
        }
        out.internClass(new ImmutableClassDef(PROBE, 17, "Ljava/lang/Object;", List.of(), null,
                Set.of(), List.of(), markers));
        var dest = new FileDataStore(new File(args[1]));
        try { out.writeTo(dest); } finally { dest.close(); }
        System.out.println("Instrumented "+visited.size()+" development methods");
    }
}
