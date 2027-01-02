package flat.tree;

import flat.util.SyntaxUtils;

/** Run with the bootstrap compiler on the classpath. */
public final class NullableCallTest {
    private static void check(String source, String expected) {
        if (!expected.equals(SyntaxUtils.strictStripGenerics(source))) {
            throw new AssertionError(source);
        }
    }

    public static void main(String[] args) {
        check("waitFor<Object?>(name)", "waitFor(name)");
        check("read<Pair<K?, V?>>(key)", "read(key)");
        check("a < b ? c : d > e", "a < b ? c : d > e");
        check("a < b?.value > c", "a < b?.value > c");
        check("a < b ? > c", "a < b ? > c");
    }
}
