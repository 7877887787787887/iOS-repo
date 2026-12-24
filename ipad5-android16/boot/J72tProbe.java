public final class J72tProbe {
    public static void main(String[] args) {
        System.out.println("J72t Android runtime executed DEX");
        System.out.println("VM " + System.getProperty("java.vm.name") + " " + System.getProperty("java.vm.version"));
        System.out.println("CPU " + System.getProperty("os.arch"));
        System.out.println("OS kernel " + System.getProperty("os.version"));
        String encoded = android.util.Base64.encodeToString(
                "J72t".getBytes(java.nio.charset.StandardCharsets.UTF_8), android.util.Base64.NO_WRAP);
        if (!"SjcydA==".equals(encoded)) throw new AssertionError(encoded);
        System.out.println("PASS android.util.Base64");
        android.util.SparseArray<String> boards = new android.util.SparseArray<>();
        boards.put(36, "J72t");
        if (!"J72t".equals(boards.get(36))) throw new AssertionError();
        System.out.println("PASS android.util.SparseArray");
    }
}
