import com.android.apksig.ApkVerifier;
import java.io.File;
import java.util.Map;
import java.util.TreeMap;

class VerifyH4Apps {
    public static void main(String[] args) throws Exception {
        Map<String, Integer> counts = new TreeMap<>();
        int errors = 0;
        int warnings = 0;
        boolean inner = args.length > 0 && args[0].equals("--inner");
        for (int i = inner ? 1 : 0; i < args.length; i++) {
            String path = args[i];
            File app = new File(path);
            String type = app.getName().substring(app.getName().lastIndexOf('.') + 1);
            ApkVerifier.Result result = new ApkVerifier.Builder(app)
                .setMinCheckedPlatformVersion(36)
                .setMaxCheckedPlatformVersion(36)
                .build().verify();
            if (!result.isVerified() || result.getSignerCertificates().isEmpty()) {
                System.err.println("Verification failed " + app.getName() + " " + result.getAllErrors());
                errors++;
            } else {
                counts.merge(type, 1, Integer::sum);
            }
            for (var warning : result.getWarnings()) {
                System.out.println("Signature warning " + app.getName() + " " + warning.getIssue());
                warnings++;
            }
        }
        if (errors != 0 || counts.getOrDefault(inner ? "apex" : "apk", 0) == 0) {
            throw new IllegalStateException("Invalid package signatures " + errors);
        }
        System.out.println("PASS Android API 36 package signatures " + counts + ", warnings " + warnings);
    }
}
