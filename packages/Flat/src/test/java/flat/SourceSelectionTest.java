package flat;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;

/** Dependency-free regression entrypoint for command-line source selection. */
public final class SourceSelectionTest {
    private static final class Source extends File {
        int calls;
        final String canonical;

        Source(String name, String canonical) {
            super(name);
            this.canonical = canonical;
        }

        @Override public String getCanonicalPath() throws IOException {
            calls++;
            if (canonical == null) throw new IOException(getPath());
            return canonical;
        }
    }

    public static void main(String[] args) {
        Source first = new Source("first", "a");
        Source broken = new Source("broken", null);
        ArrayList<File> files = new ArrayList<>();
        Flat.addIfNotExists(files, Arrays.asList(first, broken));
        Flat.addIfNotExists(files, Collections.singletonList(new Source("alias", "a")));
        if (broken.calls != 0 || files.size() != 2) throw new AssertionError("short circuit");

        files.remove(broken);
        Source second = new Source("second", "b");
        Source alias = new Source("alias", "b");
        try {
            Flat.addIfNotExists(files, Arrays.asList(second, broken));
            throw new AssertionError("expected canonicalization failure");
        } catch (RuntimeException e) {
            if (!(e.getCause() instanceof IOException) || files.size() != 1) throw e;
        }

        first.calls = second.calls = 0;
        Source last = new Source("last", "c");
        files.add(last);
        Flat.addIfNotExists(files, Arrays.asList(second, new Source("existing", "c"), alias));
        if (!files.equals(Arrays.asList(first, last, second, alias))) {
            throw new AssertionError("preserve order and aliases within a batch");
        }
        if (first.calls != 1 || last.calls != 1 || second.calls != 1 || alias.calls != 1) {
            throw new AssertionError("resolve each path at most once per batch");
        }
    }
}
