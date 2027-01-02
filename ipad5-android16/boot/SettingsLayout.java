// Attach the guarded first layout experiment to the exact VM Settings classes.
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.builder.MutableMethodImplementation;
import com.android.tools.smali.dexlib2.builder.instruction.BuilderInstruction3rc;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.ReferenceInstruction;
import com.android.tools.smali.dexlib2.iface.reference.MethodReference;
import com.android.tools.smali.dexlib2.iface.reference.FieldReference;
import com.android.tools.smali.dexlib2.iface.instruction.OneRegisterInstruction;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.reference.ImmutableMethodReference;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import com.android.tools.smali.dexlib2.writer.io.FileDataStore;
import java.io.File;
import java.util.*;

public final class SettingsLayout {
    static final String LIST = "Landroidx/recyclerview/widget/RecyclerView;";
    static final String HOOK = "Landroidx/recyclerview/widget/J72HomeList;";
    static final String HOME = "Lcom/android/settings/homepage/TopLevelSettings;";

    static BuilderInstruction3rc call(String method, int register) {
        var ref = new ImmutableMethodReference(HOOK, method, List.of(LIST), "V");
        return new BuilderInstruction3rc(Opcode.INVOKE_STATIC_RANGE, register, 1, ref);
    }

    static Method edit(Method m, boolean list) {
        var impl = new MutableMethodImplementation(m.getImplementation());
        if (list) {
            if (!m.toString().equals(LIST+"->onLayout(ZIIII)V") || (m.getAccessFlags() & 8) != 0)
                throw new IllegalArgumentException("Unexpected list layout signature");
            impl.addInstruction(0, call("firstLayout", impl.getRegisterCount()-6));
        } else {
            if (!m.getReturnType().equals(LIST)) throw new IllegalArgumentException("Unexpected list type");
            int returns = 0;
            for (int i=impl.getInstructions().size()-1; i>=0; i--) {
                var op = impl.getInstructions().get(i);
                if (op.getOpcode() != Opcode.RETURN_OBJECT) continue;
                ++returns;
                impl.replaceInstruction(i, call("remember", ((OneRegisterInstruction)op).getRegisterA()));
                impl.addInstruction(i+1, op);
            }
            if (returns != 1) throw new IllegalArgumentException("Unexpected list creation");
        }
        return new ImmutableMethod(m.getDefiningClass(), m.getName(), m.getParameters(), m.getReturnType(),
                m.getAccessFlags(), m.getAnnotations(), m.getHiddenApiRestrictions(), impl);
    }

    // AndroidX is optimized in this APK. Methods in the build AAR may be
    // absent at runtime. Resolve members against the packaged hierarchy.
    static void verifyLinks(ClassDef helper, String primary, Opcodes ops) throws Exception {
        Map<String, ClassDef> classes = new HashMap<>();
        classes.put(HOOK, helper);
        for (ClassDef c : DexFileFactory.loadDexFile(new File(primary), ops).getClasses())
            if (c.getType().startsWith("Landroidx/recyclerview/widget/")) classes.put(c.getType(), c);
        int checked = 0;
        for (var m : helper.getMethods()) {
            if (m.getImplementation() == null) continue;
            for (var instruction : m.getImplementation().getInstructions()) {
                if (!(instruction instanceof ReferenceInstruction ri)) continue;
                var ref = ri.getReference();
                boolean method = ref instanceof MethodReference;
                if (!method && !(ref instanceof FieldReference)) continue;
                String owner = method ? ((MethodReference)ref).getDefiningClass()
                                      : ((FieldReference)ref).getDefiningClass();
                if (!owner.startsWith("Landroidx/")) continue;
                String sig = ref.toString().substring(owner.length());
                boolean found = false;
                for (String cls = owner; classes.containsKey(cls); cls = classes.get(cls).getSuperclass()) {
                    var c = classes.get(cls);
                    Iterable<? extends Member> members = method ? c.getMethods() : c.getFields();
                    for (Member member : members) {
                        if (member.toString().equals(cls+sig)
                                && (cls.equals(HOOK) || (member.getAccessFlags() & 2) == 0)) {
                            found = true;
                            break;
                        }
                    }
                    if (found) break;
                }
                // These Android View and ViewGroup methods are inherited by RecyclerView.
                if (!found && !(owner.equals(LIST) && Set.of("->getWidth()I", "->getHeight()I",
                        "->getMeasuredHeight()I", "->getMeasuredWidth()I", "->getChildCount()I",
                        "->getChildAt(I)Landroid/view/View;", "->getPaddingTop()I", "->getPaddingBottom()I",
                        "->getPaddingLeft()I", "->getPaddingRight()I").contains(sig)))
                    throw new IllegalStateException("Unresolved dependency " + ref);
                ++checked;
            }
        }
        if (checked == 0) throw new IllegalStateException("No support library references");
        System.out.println("Verified " + checked + " helper references");
    }

    public static void main(String[] args) throws Exception {
        var ops = Opcodes.forApi(36);
        boolean list = args.length == 2;
        DexFile input = DexFileFactory.loadDexFile(new File(args[0]), ops);
        var out = new DexPool(ops);
        int changed = 0;
        for (ClassDef c : input.getClasses()) {
            if (!c.getType().equals(list ? LIST : HOME)) {
                out.internClass(c);
                continue;
            }
            var methods = new ArrayList<Method>();
            for (Method m : c.getMethods()) {
                if (m.getName().equals(list ? "onLayout" : "onCreateRecyclerView")) {
                    methods.add(edit(m, list));
                    ++changed;
                } else methods.add(m);
            }
            out.internClass(new ImmutableClassDef(c.getType(), c.getAccessFlags(), c.getSuperclass(),
                    c.getInterfaces(), c.getSourceFile(), c.getAnnotations(), c.getFields(), methods));
        }
        if (changed != 1) throw new IllegalArgumentException("Missing or ambiguous method");
        if (!list) {
            var classes = DexFileFactory.loadDexFile(new File(args[2]), ops).getClasses();
            if (classes.size() != 1 || !classes.iterator().next().getType().equals(HOOK))
                throw new IllegalArgumentException("Unexpected helper");
            verifyLinks(classes.iterator().next(), args[3], ops);
            out.internClass(classes.iterator().next());
        }
        var dest = new FileDataStore(new File(args[1]));
        try { out.writeTo(dest); } finally { dest.close(); }
    }
}
