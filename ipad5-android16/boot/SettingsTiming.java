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
    static final String WIDGET = "Landroidx/recyclerview/widget/";
    static final Map<String, List<String>> views = Map.of(
            WIDGET+"RecyclerView;", List.of("setAdapter", "onMeasure", "onLayout", "draw", "dispatchLayout",
                    "dispatchLayoutStep1", "dispatchLayoutStep2", "dispatchLayoutStep3"),
            WIDGET+"RecyclerView$Adapter;", List.of("createViewHolder", "bindViewHolder"),
            WIDGET+"LinearLayoutManager;", List.of("onLayoutChildren", "fill", "layoutChunk"));
    static boolean firstDraw;
    static String owner;
    static final String DONE = "finished";
    static final Map<String, List<String>> lifecycle = Map.of(
            ROOT+"homepage/SettingsHomepageActivity;", List.of("onCreate", "onStart",
                    "initHomepageContainer", "initSearchBarView", "initSplitPairRules",
                    "showSuggestionFragment", "updateHomepageBackground", "updateSplitLayout"),
            ROOT+"homepage/TopLevelSettings;", List.of("onAttach", "onCreate", "onCreatePreferences",
                    "onStart", "onCreateRecyclerView", "onCreateAdapter"),
            ROOT+"dashboard/DashboardFragment;", List.of("onAttach", "onCreate", "onCreatePreferences",
                    "onViewCreated", "onStart", "onResume", "refreshAllPreferences", "displayResourceTiles",
                    "refreshDashboardTiles", "checkUiBlocker", "updatePreferenceStates",
                    "updatePreferenceVisibility", "displayResourceTilesToScreen"));
    static Map<String, List<String>> sites;
    static final List<Method> markers = new ArrayList<>();
    static final Set<String> visited = new HashSet<>();
    static final ImmutableMethodReference log = new ImmutableMethodReference("Landroid/util/Log;",
            "i", List.of("Ljava/lang/String;", "Ljava/lang/String;"), "I");

    static ImmutableMethodReference marker(String label) {
        String name = "mark"+markers.size();
        var code = firstDraw ? viewMarker(label) : new ImmutableMethodImplementation(2, List.of(
            new ImmutableInstruction21c(Opcode.CONST_STRING, 0, new ImmutableStringReference("J72Settings")),
            new ImmutableInstruction21c(Opcode.CONST_STRING, 1, new ImmutableStringReference(label)),
            new ImmutableInstruction35c(Opcode.INVOKE_STATIC, 2, 0, 1, 0, 0, 0, log),
            new ImmutableInstruction10x(Opcode.RETURN_VOID)), List.of(), List.of());
        markers.add(new ImmutableMethod(owner, name, List.of(), "V", 9, Set.of(), Set.of(), code));
        return new ImmutableMethodReference(owner, name, List.of(), "V");
    }

    static ImmutableMethodImplementation viewMarker(String label) {
        var flag = new ImmutableFieldReference(owner, DONE, "Z");
        var body = new ArrayList<ImmutableInstruction>();
        body.add(new ImmutableInstruction31c(Opcode.CONST_STRING_JUMBO, 0, new ImmutableStringReference("J72Views")));
        body.add(new ImmutableInstruction31c(Opcode.CONST_STRING_JUMBO, 1, new ImmutableStringReference(label)));
        body.add(new ImmutableInstruction35c(Opcode.INVOKE_STATIC, 2, 0, 1, 0, 0, 0, log));
        if (label.equals("end RecyclerView.draw")) {
            body.add(new ImmutableInstruction11n(Opcode.CONST_4, 0, 1));
            body.add(new ImmutableInstruction21c(Opcode.SPUT_BOOLEAN, 0, flag));
        }
        int skip = 2 + body.stream().mapToInt(ImmutableInstruction::getCodeUnits).sum();
        body.add(0, new ImmutableInstruction21t(Opcode.IF_NEZ, 0, skip));
        body.add(0, new ImmutableInstruction21c(Opcode.SGET_BOOLEAN, 0, flag));
        body.add(new ImmutableInstruction10x(Opcode.RETURN_VOID));
        return new ImmutableMethodImplementation(2, body, List.of(), List.of());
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
        firstDraw = args.length == 3 && args[2].equals("--views");
        if (args.length != 2 && !firstDraw) throw new IllegalArgumentException("Unexpected probe");
        owner = firstDraw ? WIDGET+"J72Views;" : ROOT+"homepage/J72Timing;";
        sites = firstDraw ? views : lifecycle;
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
        var fields = new ArrayList<ImmutableField>();
        if (firstDraw) fields.add(new ImmutableField(owner, DONE, "Z", 10, null, Set.of(), Set.of()));
        out.internClass(new ImmutableClassDef(owner, 17, "Ljava/lang/Object;", List.of(), null,
                Set.of(), fields, markers));
        var dest = new FileDataStore(new File(args[1]));
        try { out.writeTo(dest); } finally { dest.close(); }
        System.out.println("Instrumented "+visited.size()+" development methods");
    }
}
