package flat.tree;

import flat.Flat;
import flat.tree.annotations.Annotation;
import flat.tree.annotations.VarAnnotation;
import flat.tree.variables.FieldDeclaration;
import flat.tree.variables.Variable;
import flat.tree.variables.VariableDeclaration;
import flat.util.Location;
import java.io.File;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

/** Run with the same isolated engine as OverlaySignatureTest; argument: serial or parallel. */
public final class AssignmentAnnotationTest {
    private static final Location LOCATION = Location.INVALID;
    private static Program program;

    private static Assignment assignment(VariableDeclaration target, boolean declares) {
        Assignment a = new Assignment(target.getParent(), LOCATION);
        Variable ref = new Variable(a, LOCATION);
        ref.setDeclaration(target);
        a.setAssigneeNode(ref);
        Literal rhs = new Literal(a, LOCATION);
        rhs.value = "1";
        a.addChild(rhs);
        a.wasDeclaration = declares;
        return a;
    }

    private static final class SharedField extends FieldDeclaration {
        Runnable beforeNext;

        SharedField(Node parent) { super(parent, LOCATION); }

        @Override public ArrayList<Annotation> getAnnotations() {
            ArrayList<Annotation> live = super.getAnnotations();
            if (beforeNext == null) return live;
            Runnable gate = beforeNext;
            beforeNext = null;
            // Pause a real duplicate check after acquiring the live iterator.
            return new ArrayList<Annotation>() {
                @Override public Iterator<Annotation> iterator() {
                    Iterator<Annotation> iterator = live.iterator();
                    gate.run();
                    return iterator;
                }
            };
        }
    }

    private static void decode(Assignment assignment) {
        if (!assignment.onAfterDecoded()) throw new AssertionError("decode failed");
    }

    public static void main(String[] args) throws Exception {
        File output = File.createTempFile("assignment-", ".js");
        output.deleteOnExit();
        Flat controller = new Flat(new String[] {"-install-dir", ".", "-target", "es6",
            "-engine-jar", System.getProperty("flat.test.engineJar"), "-o", output.getAbsolutePath()}) {
            @Override public SyntaxTree getTree() {
                return program == null ? super.getTree() : program.getTree();
            }
        };
        controller.isTesting = true;
        program = new Program(controller, new SyntaxTree(new File[0], new String[0], controller) {
            @Override public Program getRoot() { return program; }
        });
        FileDeclaration file = new FileDeclaration(program, LOCATION, new File("Owner.flat"));
        ClassDeclaration owner = new ClassDeclaration(file, LOCATION);
        owner.setName("Owner");
        file.addChild(owner);
        int[] visits = {0};
        LocalDeclaration local = new LocalDeclaration(owner, LOCATION) {
            @Override public boolean onAfterDecoded() {
                visits[0]++;
                return super.onAfterDecoded();
            }
        };
        local.setName("local");
        local.addAnnotation(new VarAnnotation(local, LOCATION));
        decode(assignment(local, true));
        if (visits[0] != 1) throw new AssertionError("initializer lost declaration decode");

        SharedField field = new SharedField(owner);
        field.setName("shared");
        VarAnnotation annotation = new VarAnnotation(field, LOCATION);
        field.addAnnotation(annotation);
        Assignment write = assignment(field, false);
        Iterator<Annotation> original = field.getAnnotations().iterator();
        if ("parallel".equals(args[0])) {
            FutureTask<Void> worker = new FutureTask<>(() -> { decode(write); return null; });
            field.beforeNext = () -> {
                new Thread(worker).start();
                try {
                    worker.get(10, TimeUnit.SECONDS);
                } catch (Exception e) {
                    throw new AssertionError(e);
                }
            };
            if (!annotation.checkDuplicate(field, false) || !worker.isDone()) {
                throw new AssertionError("duplicate check did not overlap assignment");
            }
        } else if ("serial".equals(args[0])) {
            decode(write);
        } else throw new IllegalArgumentException(args[0]);
        if (original.next() != annotation || original.hasNext() || annotation.getParent() != field) {
            throw new AssertionError("write changed declaration annotations");
        }
        System.out.println(args[0] + " passed");
    }
}
