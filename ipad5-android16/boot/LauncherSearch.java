// Apply the compiled AOSP search callback to the pinned VM launcher.
// Never copy the temporary superclass, constructor, fields or compilation stubs.
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.iface.DexFile;
import com.android.tools.smali.dexlib2.iface.Method;
import com.android.tools.smali.dexlib2.immutable.ImmutableMethod;
import com.android.tools.smali.dexlib2.rewriter.DexRewriter;
import com.android.tools.smali.dexlib2.rewriter.Rewriter;
import com.android.tools.smali.dexlib2.rewriter.RewriterModule;
import com.android.tools.smali.dexlib2.rewriter.Rewriters;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

class LauncherSearch {
    private static boolean callback(Method m) {
        return m.getDefiningClass().equals(
                "Lcom/android/launcher3/allapps/search/AppsSearchContainerLayout;")
                && m.getName().equals("onSearchResult")
                && m.getParameterTypes().equals(List.of("Ljava/lang/String;", "Ljava/util/ArrayList;"))
                && m.getReturnType().equals("V");
    }

    private static Method find(DexFile dex) {
        Method result = null;
        for (var c : dex.getClasses()) {
            for (var m : c.getMethods()) {
                if (!callback(m)) continue;
                if (result != null || m.getImplementation() == null) {
                    throw new IllegalArgumentException("Ambiguous search callback");
                }
                result = m;
            }
        }
        if (result == null) throw new IllegalArgumentException("Missing search callback");
        return result;
    }

    private static DexFile replace(DexFile dex, Method replacement) {
        return new DexRewriter(new RewriterModule() {
            @Override public Rewriter<Method> getMethodRewriter(Rewriters rewriters) {
                return m -> !callback(m) ? m : new ImmutableMethod(m.getDefiningClass(),
                        m.getName(), m.getParameters(), m.getReturnType(), m.getAccessFlags(),
                        m.getAnnotations(), m.getHiddenApiRestrictions(),
                        replacement.getImplementation());
            }
        }).getDexFileRewriter().rewrite(dex);
    }

    public static void main(String[] args) throws Exception {
        var source = DexFileFactory.loadDexFile("input.dex", null);
        var original = find(source);
        var changed = find(DexFileFactory.loadDexFile("classes.dex", null));
        DexFileFactory.writeDexFile("result.dex", replace(source, changed));
        var result = DexFileFactory.loadDexFile("result.dex", null);
        find(result);
        // Compare after the same serialization pass, removing the intentional
        // method change. This catches any additional differences in the DEX.
        DexFileFactory.writeDexFile("reference.dex", source);
        DexFileFactory.writeDexFile("restored.dex", replace(result, original));
        if (Files.mismatch(Path.of("reference.dex"), Path.of("restored.dex")) != -1
                || Files.mismatch(Path.of("reference.dex"), Path.of("result.dex")) == -1) {
            throw new IllegalStateException("Unexpected Launcher3 method changes");
        }
    }
}
