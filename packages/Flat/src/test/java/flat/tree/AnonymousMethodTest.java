package flat.tree;

import flat.Flat;
import flat.util.Location;
import java.io.File;
import java.util.Arrays;
import java.util.HashSet;
import java.util.concurrent.FutureTask;

/** Run like OverlaySignatureTest, with an isolated -Dflat.test.engineJar. */
public final class AnonymousMethodTest {
    private static Program program;

    public static void main(String[] args) throws Exception {
        File output = File.createTempFile("anonymous-", ".js", new File("."));
        output.deleteOnExit();
        Flat controller = new Flat(new String[] {"-install-dir", ".", "-target", "es6",
            "-engine-jar", System.getProperty("flat.test.engineJar"), "-o", output.getAbsolutePath()});
        controller.isTesting = true;
        program = new Program(controller, new SyntaxTree(new File[0], new String[0], controller));

        String[] expected = names(owner("a/b"));
        String[] other = names(owner("a_b"));
        if (!Arrays.equals(expected, names(owner("a/b")))) {
            throw new AssertionError("unrelated owner changed " + Arrays.toString(expected));
        }
        HashSet<String> unique = new HashSet<>(Arrays.asList(expected));
        unique.addAll(Arrays.asList(other));
        if (unique.size() != expected.length + other.length) throw new AssertionError("collision");

        ClassDeclaration left = owner("a/b"), right = owner("a_b");
        FutureTask<String[]> task = new FutureTask<>(() -> names(right));
        new Thread(task).start();
        if (!Arrays.equals(expected, names(left)) || !Arrays.equals(other, task.get())) {
            throw new AssertionError("parallel owners");
        }

        Location first = new Location(1, 0, 10, 15);
        Location second = new Location(1, 6, 16, 21);
        ClassDeclaration forward = owner("pkg"), reverse = owner("pkg");
        String a = forward.generateAnonymousFunction(first).getName();
        String b = forward.generateAnonymousFunction(second).getName();
        if (a.equals(b) || !b.equals(reverse.generateAnonymousFunction(second).getName())
            || !a.equals(reverse.generateAnonymousFunction(first).getName())) {
            throw new AssertionError("source identities depend on visit order");
        }

        ClassDeclaration occupied = owner("a/b");
        BodyMethodDeclaration user = new BodyMethodDeclaration(occupied, Location.INVALID);
        user.setName(expected[0]);
        occupied.addChild(user);
        if (Arrays.asList(names(occupied)).contains(user.getName())) {
            throw new AssertionError("shadowed existing method");
        }
    }

    private static String[] names(ClassDeclaration owner) {
        return new String[] {owner.generateAnonymousFunction().getName(),
            owner.generateAnonymousFunction().getName()};
    }

    private static ClassDeclaration owner(String pkg) {
        FileDeclaration file = new FileDeclaration(program, Location.INVALID, new File("A.flat"));
        ClassDeclaration owner = new ClassDeclaration(file, Location.INVALID);
        owner.setName("A");
        file.addChild(owner);
        file.getPackage().location = pkg;
        return owner;
    }
}
