# Flat language conformance inventory

This is an index of **source evidence**, not a pass report. Each family groups related examples, not equivalent programs. For example, scalar `native` syntax has a parser example **and a direct binding rejection**; a generated array shift test says nothing about scalar acceptance. Missing stages mean *not indexed*, not unsupported. No row certifies Java parity, suite registration, production Core, or self-hosting.

Read a family from top to bottom:

- `README` maps each [feature table](../README.md#language-coverage) label exactly once. `Web` gives an exact excerpt under [Flat-Website routes](../packages/Flat-Website/src/routes/) (`route/+page.svelte`). Posts are historical design examples, not a normative grammar. Use the class-types overview rather than its stub children.
- `Java` names a comparison point under the [bootstrap oracle tree](../packages/Flat-Java-Compiler/src/main/flat/tree/) (`path/Class.method` → `path/Class.java`). A nearby method does not imply identical syntax or behavior. Compare actual diagnostics, output and effect order before drawing conclusions.
- Stage rows give `file stem: exact test name` in `packages/Flat-…` (`_Test.flat`; exact directories in [check.py](language-conformance/check.py)). `lex` = Lexer, `parse` = Parser, `parser-core` = `packages/Parser-Core`, `index` = Declaration-Index, `bind` = Name-Binding, `type` = Type-System, `ir` = Bound-IR including lowering, `emit` = ES6-Bound-Writer, `node` = writer test invoking Node directly or through the indicated `via` helper, `driver` = Compiler. Some tests construct inputs below the source level. Even a Node assertion need not exercise the driver.
- `Gap` means no corresponding Flat test cited here. `Open` proposes an **unverified interaction**, not an observed failure. Check valid and invalid variants, ranges and diagnostics, selection, lowering, emitted code and generated behavior on the same input before closing one. Record run provenance separately.

Edit this file directly. Add a level-two family or extend an existing one with one bullet per reference and a concrete open question. From the root run:

```sh
python3 -B docs/language-conformance/check.py
python3 -B docs/language-conformance/test_check.py
```

These offline checks catch README label drift, missing files, stale excerpts, methods and test names, misplaced stages and loss of direct Node calls. They use repository formatting conventions, not language parsers. Review renamed examples and changed assertions manually; new website pages, oracle methods and tests are not automatically inventoried.

## Packages, imports and lookup

- README: Explicit static imports
- Java: Import.decodeStatement
- parse: ImportParser: can parse import declaration
- parse: ImportParser: only a complete import path publishes an AST node
- parse: PackageParser: only a complete package path publishes an AST node
- parse: PrimitiveClassParser: public var retains visibility and modifier range
- parse: PrimitiveClassParser: static import visibility distinguishes exported and private members
- bind: primitive/PrimitiveClassPartitionBinder: namespace imports select distinct Widget identities without renaming syntax
- bind: primitive/PrimitiveClassPartitionBinder: namespace missing imports retain canonical diagnostics
- bind: primitive/PrimitiveClassPartitionBinder: infers owner generic constructor through a source-owned array receiver
- bind: primitive/PrimitiveClassPartitionBinder: forwarded receiver retains generic owner identity
- bind: primitive/PrimitiveClassPartitionBinder: explicit static collisions preserve use range and canonical order
- bind: primitive/PrimitiveClassPartitionBinder: missing static owner and alias imports reject actual metadata ranges
- index: DeclarationScope: duplicate winner and diagnostics are deterministic across schedules
- bind: LayeredBindingLookup: lookup precedence covers locals parameters members types package and imports
- bind: BindingDiagnostics: unresolved and ambiguous diagnostics are stable and source ranged
- Open: Does a nested type shadow a conflicting imported alias identically when file completion order reverses?

## Main and generated entrypoint

- Web: docs/getting-started/hello-world: public static main(String[] args)
- Java: ClassDeclaration.decodeStatement
- emit: Es6EntrypointEmitter: rejects incompatible signatures and wrapper representations
- emit: Es6EntrypointEmitter: declared array argv requires matching storage constructor evidence
- driver: CompilerPackage: external allocation writes independent receiver backing and count storage
- driver: CompilerPackage: rejects noncanonical argument collection
- driver: CompilerCli: ordinary CLI accepts explicit Node runtime for library and selected main
- emit: Es6ArtifactOutput: file only and directory only options preserve destination policy
- emit: Es6ArtifactOutput: rejects non es6 and missing output policy
- driver: CompilerCli: production String wrapper argv uses its selected native-string constructor
- node: Es6HelloExecution: assembles commits and executes minimal Hello Flat artifact under Node
- Open: Can an overloaded main receive the documented String array with empty and non-ASCII CLI arguments intact?

## Classes, inheritance, traits and interfaces

- parse: PrimitiveClassParser: nullable indexed result retains suffix
- parse: PrimitiveClassParser: consecutive getters retain array headers and separate defaults
- parse: PrimitiveClassParser: missing getter value reports the next array header
- driver: CompilerPackage: consecutive getters execute inherited scalar and array defaults

- README: Abstract methods with implicit Unit
- README: Root class metadata
- bind: primitive/PrimitiveCanonicalTextConversion: declared metadata names respect lexical shadowing
- README: Class literals in field initializers
- bind: primitive/PrimitiveExpressionBinder: initializer type literals retain owner and metadata identities
- bind: primitive/PrimitiveClassPartitionBinder: instance callback reference captures lexical receiver and forwards a checked prefix
- bind: primitive/PrimitiveClassPartitionBinder: guarded snapshot supports member writes and subsequent reads
- bind: primitive/PrimitiveClassPartitionBinder: simple interpolation argument retains guard proof until call
- bind: primitive/PrimitiveClassPartitionBinder: missing metadata retains constructor context and argument range
- bind: primitive/PrimitiveClassPartitionBinder: field calls bind metadata and defaults
- ir: BoundIR: root metadata rejects an initializer owned by another declaration
- node: Es6RepresentationExecution via execute: declared metadata constructs once per owner without replacing type tokens
- driver: CompilerPackage: Airship Flat runtime builds a real package executable and Node runs its production dependency
- README: Abstract data bases
- README: Ignored data fields
- parse: PrimitiveClassParser: data ignore preserves mutable storage but omits constructor inputs
- parse: PrimitiveClassParser: data ignore promotes private and implicit storage as in Java
- parse: PrimitiveClassParser: data ignore rejects duplicate markers and nonstorage members
- README: Nested data classes
- parse: PrimitiveClassParser: nested data declaration owns its fields and ordered constructor inputs
- parse: PrimitiveClassParser: nested data declaration rejects missing and duplicate names at the header
- README: Dotted nested imports
- bind: primitive/PrimitiveClassPartitionBinder: nested static field follows the imported root and canonical child identity
- parse: PrimitiveClassParser: nested visibility retains explicit private and static modifiers
- bind: primitive/PrimitiveClassPartitionBinder: dotted import selects the exact nested identity in either source order
- bind: primitive/PrimitiveClassPartitionBinder: file companions stay lexical while namespace imports select roots in either order
- README: Nested class names in lexical scope
- parse: PrimitiveClassParser: arrow methods stop at nested classes without splitting class access
- parse: PrimitiveClassParser: missing nested name after arrow reports the child header
- driver: CompilerPackage: arrow method and nested calculator execute under the same owner
- README: Trait method overlays
- parse: PrimitiveClassParser: trait overlay keeps canonical identity and method source ranges
- README: Same-owner nested class overlays
- README: Unnamed callback inputs in interface declarations
- README: Inherited applied receiver
- bind: primitive/PrimitiveClassPartitionBinder: declaring owner reads private applied storage with substitution
- bind: primitive/PrimitiveClassPartitionBinder: covariant iterator result keeps concrete type
- bind: primitive/PrimitiveClassPartitionBinder: covariant cursor result
- bind: primitive/PrimitiveClassPartitionBinder: forwarded results keep target scope
- bind: primitive/PrimitiveClassPartitionBinder: class implements applied trait without Array in scope
- bind: primitive/PrimitiveClassPartitionBinder: external receiver reads applied parent storage
- bind: primitive/PrimitiveClassPartitionBinder: applied cursor result preserves the element type
- bind: primitive/PrimitiveClassPartitionBinder: implicit inherited storage uses applied parent slots
- bind: primitive/PrimitiveClassPartitionBinder: applied child callback retains the selected ancestor and substituted input
- bind: primitive/PrimitiveClassPartitionBinder: applied child reads inherited field and getter through substituted parent
- Web: docs/class-types: traits and interfaces cannot have formal constructors
- Java: Trait.decodeStatement
- Java: InterfaceDeclaration.decodeStatement
- Java: DataClassDeclaration.checkAddDataClassFunctionality
- parse: PrimitiveClassParser: abstract modifier starts a new contract after an arrow call
- parse: PrimitiveClassParser: abstract visitor stops at its parameter list
- parse: PrimitiveClassParser: visitor contracts reject incomplete signatures and bodies
- bind: primitive/PrimitiveInheritanceBinder: abstract visitor requires a concrete implementation of the same slot
- parse: PrimitiveClassParser: retains field inputs and method contract on a data base
- parse: PrimitiveClassParser: data constructor uses only uninitialized visible instance storage
- parse: PrimitiveClassParser: only synthesized data constructors retain data provenance without local fields
- bind: primitive/PrimitiveInheritanceBinder: implicit data child forwards inherited inputs to the selected parent constructor
- bind: primitive/PrimitiveInheritanceBinder: implicit data child forwards matching storage to an explicit data parent
- bind: primitive/PrimitiveClassBinder: implicit data inputs default to their own storage without changing declared types
- parse: PrimitiveClassParser: rejects repeated or reversed data modifiers at the offending token
- parse: PrimitiveClassParser: callback input can omit its own name
- parse: PrimitiveClassParser: nested type is not an outer field
- parse: FlatSourceTypePartitioner: real Future overlay replaces nested methods but not the owner or super constructor
- parse: PrimitiveClassParser: nested overlays require the same owner and declaration shape
- parse: PrimitiveClassParser: selected target children retain their declaration source under the base owner
- bind: primitive/PrimitiveClassPartitionBinder: target child identity and lexical membership survive context binding
- bind: primitive/PrimitiveInheritanceBinder: rejects mismatched callback signature on implemented trait
- bind: primitive/PrimitiveClassPartitionBinder: trait substitution resolves imported concrete type in implementation source scope
- node: Es6InheritanceExecution: child override dispatches virtually through parent method slot
- driver: Compiler: package linker executes a nested replacement on an inherited generic receiver
- Open: Which declaration wins when two imported generic traits supply the same callback default to a nested class?

## Construction and delegation

- parse: PrimitiveClassParser: arrow constructor call owns nested arguments and leaves the next method
- parse: PrimitiveClassParser: arrow constructor rejects a bare name without a call
- driver: CompilerPackage: arrow constructor calls the receiver once after field initialization

- Java: Constructor.decodeStatement
- parse: PrimitiveClassParser: parent delegation owns its nested body but not the next method
- bind: primitive/PrimitiveInheritanceBinder: split parent call keeps validation in pre-base setup
- bind: primitive/PrimitiveInheritanceBinder: trailing parent delegation follows the terminal child initializer
- ir: BoundConstructorPlan: constructor plan snapshots stages and survives all recursive lowering
- emit: Es6ConstructorPlanExecution: empty field stages emit neither a helper nor a call
- driver: CompilerPackage: configured package capacity accepts more than sixty four sources deterministically
- emit: Es6ConstructorPlanExecution: trailing parent initialization shares the child receiver
- driver: CompilerPackage: delegated constructor executes its body before the selected parent
- README: Named parent constructor arguments
- parse: PrimitiveClassParser: leading super statement retains parent arguments before constructor effects
- parse: PrimitiveClassParser: root constructor rejects an empty super statement at the call
- parse: PrimitiveClassParser: parent call preserves labels ranges and nested commas
- parse: PrimitiveClassParser: duplicate parent label reports the second name
- bind: primitive/PrimitiveInheritanceBinder: named parent call selects overload and keeps source ordered slots
- ir: BoundParentEvidence: construction slots survive lowering and require every mandatory argument
- ir: BoundParentEvidence: parent argument slots survive lowering and reject missing required parameters
- emit: Es6ConstructorPlanExecution: parent operands are captured in source order before filling default holes
- README: Same-receiver constructor delegation
- README: Applied constructor parameter types
- README: Named-only constructor parameters
- parse: PrimitiveClassParser: receiver labels preserve field writes and named only limits
- parse: PrimitiveClassParser: receiver label missing a name points to the closing parenthesis
- driver: CompilerPackage: receiver label stores before the body and rejects positional construction
- parse: PrimitiveClassParser: constructor colon follows the full type and preserves defaults
- bind: primitive/PrimitiveClassBinder: promoted constructor fields retain declared mutability
- parse: PrimitiveClassParser: compact nullable constructor labels retain defaults and source indexes
- parse: PrimitiveClassParser: compact nullable constructor labels reject repeated nullable suffixes
- driver: CompilerPackage: compact nullable constructor labels execute defaults and reject positional input
- parse: PrimitiveClassParser: constructor colon requires a name at the next token
- bind: primitive/PrimitiveClassBinder: delegating constructor cannot pass a named parameter positionally
- type: OverloadResolver: constructor labels restrict positional applicability before ranking
- README: Calls in constructor defaults
- README: Empty array defaults
- bind: primitive/PrimitiveClassPartitionBinder: empty parameter defaults distinguish declared and native arrays
- bind: primitive/PrimitiveClassPartitionBinder: constructor default resolves a qualified static call with earlier parameters
- parse: PrimitiveClassParser: constructor defaults retain inner calls and following parameters
- parse: PrimitiveClassParser: constructor default reports the mismatched inner delimiter
- bind: primitive/PrimitiveClassPartitionBinder: field initializer instantiates explicit static factory before checking storage
- bind: primitive/PrimitiveClassPartitionBinder: field and parameter defaults apply both arguments to matching constructors
- bind: primitive/PrimitiveClassPartitionBinder: publishes forwarded constructor results before binding earlier consumers
- bind: primitive/PrimitiveClassPartitionBinder: ambiguous forwarding overloads do not select a constructor result
- bind: primitive/PrimitiveClassPartitionBinder: cyclic forwarding does not publish a concrete result to typed consumers
- driver: CompilerPackage: full Core character bridges preserve String boxed and native storage
- driver: Compiler: package linker executes a dotted generic call after a call with constructor defaults
- README: Named generic constructor arguments
- bind: primitive/PrimitiveClassPartitionBinder: a nested receiver call reads condition capture before effects
- bind: primitive/PrimitiveClassPartitionBinder: array argument conditions resolve members in the caller scope
- bind: primitive/PrimitiveClassPartitionBinder: declared applied return supplies nested constructor context
- bind: primitive/PrimitiveClassPartitionBinder: nullable applied left supplies fallback constructor context
- bind: primitive/PrimitiveClassPartitionBinder: map callback sees guarded fallback result from a promoted field
- bind: primitive/PrimitiveClassPartitionBinder: explicit generic construction keeps a hole before the last label
- node: Es6GenericExecution: named generic construction evaluates supplied arguments in source order
- type: GenericSemantics: owner evidence retention
- type: GenericSemantics: lookup misses preserve the original parameter only when applied
- bind: primitive/PrimitiveClassBinder: sparse named construction leaves lazy inputs out of setup
- node: Es6RepresentationExecution via execute: sparse constructor plan defers slot two until each read
- README: Constructor field inputs
- Java: Constructor.decodeStatement
- parse: PrimitiveClassParser: constructor delegation retains mixed arguments and label ranges in both bodies
- parse: PrimitiveClassParser: constructor delegation rejects positional arguments after labels
- bind: primitive/PrimitiveClassBinder: receiver parameter must initialize existing instance storage
- ir: BoundConstructorPlan: constructor plan snapshots stages and survives all recursive lowering
- node: Es6ClassExecution: executes visible constructor parameter field synthesis
- Open: Does a named default that throws during delegation prevent parent and child field effects from replaying?

## Fields, properties and lazy defaults

- Java: annotations/LazyAnnotation.onApplied
- parse: PrimitiveFunctionParser: lazy parameter retains its type range and rejects duplicate modifiers
- type: GenericSemantics: lazy slots are immutable and bounded by parameter arity
- bind: primitive/PrimitiveFunctionBinder: lazy inputs retain their checked value type and reject writes
- bind: primitive/PrimitiveClassBinder: named lazy inputs stay out of eager setup
- emit: Es6UnitOrchestrator: lazy operands reject suspension but allow promise preserving calls
- ir: LoweringPass: lowering preserves lazy parameter evaluation mode
- emit: Es6UnitOrchestrator: lazy parameter reads invoke only the selected lexical slot
- driver: CompilerPackage: lazy arguments skip unused effects and replay on every read
- README: Semicolonless stored fields
- parse: PrimitiveClassParser: static constant ends before a bare method with a typed parameter
- parse: PrimitiveClassParser: semicolonless fields end before later line bare methods
- parse: PrimitiveClassParser: same line methods and incomplete calls do not terminate fields
- README: Consecutive initialized mutable fields
- README: Instance lazy getters
- Java: variables/VariableDeclaration.getLazy
- ir: BoundIR: lazy instance lowering preserves receiver and virtual getter dispatch
- README: Typed static lazy arrays
- README: Visible lazy block getters
- parse: PrimitiveClassParser: static lazy block getter keeps its modifiers and following member boundary
- parse: PrimitiveClassParser: lazy block getter rejects a setter at its keyword
- parse: PrimitiveClassParser: lazy array and generic getters separate from storage and each other
- parse: PrimitiveClassParser: lazy calls stay in initializers and missing lazy bodies fail locally
- README: Static initialization blocks
- parse: PrimitiveClassParser: async static scope retains its modifier and source range
- emit: Es6FragmentAssembler: async bootstrap charges its wrapper and gates entry after roots
- Java: StaticBlock.decodeStatement
- parse: PrimitiveClassParser: static initializer scopes preserve order and distinct source ranges
- parse: PrimitiveClassParser: static initializer reports an invalid local at its own range
- bind: primitive/PrimitiveClassBinder: static initializers bind separate local scopes without an instance receiver
- ir: LoweringPass: static dependencies follow selected recursive helpers and deduplicate field owners
- emit: Es6UnitOrchestrator: static block guard precedes dependency and body calls
- driver: CompilerPackage: static blocks run dependencies before effects once across cycles and propagate failure
- README: Mutable property alias
- parse: PrimitiveClassParser: mutable array alias publishes accessors without duplicate storage
- parse: PrimitiveClassParser: mutable alias rejects a literal at its target
- README: Mutable block property
- parse: PrimitiveClassParser: mutable static block property publishes two static methods and no storage
- parse: PrimitiveClassParser: mutable static block property requires a setter after get
- bind: primitive/PrimitiveClassBinder: static property writes use the lexical setter unless shadowed
- driver: CompilerPackage: static block property executes both setter effects and rejects invalid writes
- parse: PrimitiveClassParser: static block getter retains static dispatch and body
- parse: PrimitiveClassParser: static block getter requires a closed accessor
- type: CallTypeChecker: static getter evidence rejects method inputs
- bind: primitive/PrimitiveClassBinder: instance initializer prefix update stores through the declaring static field
- bind: primitive/PrimitiveClassBinder: field initializers retain earlier static field identities
- bind: primitive/PrimitiveClassBinder: initializer names cannot borrow later instance or unrelated fields
- node: Es6ReceiverOverloadExecution: state starts from the declaring static field and respects parameter shadowing
- parse: PrimitiveClassParser: mutable block property retains both accessors and following field
- parse: PrimitiveClassParser: mutable block property rejects a missing setter body
- bind: primitive/PrimitiveClassBinder: block property writes select the setter unless a local shadows it
- driver: Compiler: package linker executes mutable block property writes and reads
- README: Stored let fields
- parse: PrimitiveClassParser: stored let fields retain ranges and do not consume adjacent getters
- bind: primitive/PrimitiveClassBinder: stored let fields allow constructor initialization but reject method writes
- driver: CompilerPackage: stored readonly fields preserve per instance values and reject writes
- README: Read-only let getters
- parse: PrimitiveClassParser: let getter separates adjacent members without publishing storage
- parse: PrimitiveClassParser: let getter rejects writable arrows and incomplete headers
- bind: primitive/PrimitiveClassBinder: let getter has no writable storage or setter
- node: Es6ReceiverOverloadExecution: let array getter reads current receiver state under Node
- README: Bare typed arrow getters
- parse: PrimitiveClassParser: bare applied getters separate from initialized generic fields and each other
- parse: PrimitiveClassParser: malformed applied getter type does not form a member boundary
- parse: PrimitiveClassParser: nullable getters retain their suffix between stored fields
- parse: PrimitiveClassParser: nullable getter rejects repeated suffix at second question mark
- parse: PrimitiveClassParser: bare typed getter follows a nested lazy property expression
- parse: PrimitiveClassParser: same line typed getter cannot terminate an arrow expression
- README: Array-valued arrow getters
- parse: PrimitiveClassParser: array getters retain declared types and following members
- parse: PrimitiveClassParser: array getters reject incomplete types names and bodies
- node: Es6ReceiverOverloadExecution: array getter reads dispatch through the base receiver under Node
- README: Visible block getter with generic return
- README: Eager static trait fields
- parse: PrimitiveClassParser: parses eager shared fields beside instance methods
- bind: primitive/PrimitiveClassPartitionBinder: binds eager shared fields to one canonical owner
- README: Static lazy trait defaults
- README: Concrete `override visible` stored fields
- Java: PropertyMethod.validate
- Java: annotations/LazyAnnotation.decodeStatement
- parse: PrimitiveClassParser: parses semicolonless initialized field before visible constructor
- parse: PrimitiveClassParser: visible generic block getter stays separate from field and method
- parse: PrimitiveClassParser: override visible storage retains type name visibility and modifier range
- ir: BoundIR: lazy static lowering separates initialization from cached access
- node: Es6ExceptionExecution via executeLazy: lowered lazy static getter defers caches false and retries throws
- Open: After one lazy trait getter throws, are retries and caches independent across two implementing generic classes?

## Generic arguments, projection and reification

- README: Reified class parameters
- bind: primitive/PrimitiveClassPartitionBinder: empty derived types retain concrete and forwarded parent tokens
- bind: primitive/PrimitiveClassPartitionBinder: unavailable tokens fail at the parent or allocation site
- ir: BoundIR: parent evidence must match the direct parent declaration
- emit: Es6ConstructorPlanExecution: inherited tokens reach direct and normalized constructors without field stages
- parse: PrimitiveClassParser: class parameters distinguish absent bounds from supplied type references
- parse: PrimitiveClassParser: retains reified parameter names separately from bounds
- parse: PrimitiveClassParser: rejects malformed reified parameters and missing bounds
- type: GenericSemantics: reification preserves owner and ordinal identity
- bind: primitive/PrimitiveClassPartitionBinder: reified parameter bounds admit the exact declaration and its descendants
- bind: primitive/PrimitiveClassPartitionBinder: reified parameter bounds reject unrelated construction and annotation independently
- ir: BoundIR: runtime metadata requires a reified parameter of the receiver
- node: Es6RepresentationExecution via execute: preserves reified tokens during construction and forwarding
- README: Named method bounds
- parse: PrimitiveFunctionParser: bounded method parameters keep their names and bound ranges
- parse: PrimitiveFunctionParser: missing method bound points to closing angle
- bind: primitive/PrimitiveClassPartitionBinder: method bound retains the declaring owner
- README: Nested generic class declaration
- parse: PrimitiveControlStatementParser: standalone getter paths separate after stores without splitting continued values
- parse: PrimitiveControlStatementParser: same line getter without a separator remains invalid
- driver: CompilerPackage: standalone getter after a store runs once only on the taken branch
- README: Dotted generic calls after a newline
- parse: PrimitiveControlStatementParser: dotted generic calls start separate statements after calls
- parse: PrimitiveControlStatementParser: dotted comparisons and continued generic operands stay in their initializer
- driver: Compiler: package linker executes a dotted generic call after a call with constructor defaults
- README: Ordered class type parameters
- README: Generic qualified/nested field type syntax
- Web: posts/zero-cost-primitive-generics: public myGenericFunc<X, Y>(Int paramA, X paramB, Y paramC)
- Java: generics/GenericTypeParameter.validate
- parse: PrimitiveClassParser: parses ordered type parameters
- parse: PrimitiveClassParser: parses generic qualified and nested field types beside existing members
- type: TypeConversion: generic instances project only to proven positive declared ancestors
- node: Es6GenericExecution: executes ordered generic storage and reification
- Open: Can a qualified nested field with a shadowed outer parameter preserve both parameter positions in reified metadata?

## Calls, labels, defaults and overloads

- README: Bare methods with defaults after calls
- parse: FlatSourceTypePartitioner: bare method defaults survive an adjacent expression body call
- README: Contextual `range` calls
- parse: PrimitiveExpressionParser: range distinguishes ordinary arguments from a single canonical operand
- parse: PrimitiveExpressionParser: parses range safe access and match canonical forms
- README: Mixed argument shorthand
- Java: MethodCall.decodeArguments
- parse: PrimitiveExpressionParser: bare references after a label supply their own names and ranges
- parse: PrimitiveExpressionParser: named shorthand rejects duplicate labels and nonreference expressions
- parse: PrimitiveExpressionParser: rejects positional argument after ordinary named argument
- bind: primitive/PrimitiveClassBinder: mixed constructor shorthand starts at each candidate named boundary
- README: Contextual `named`
- README: Bare positional generic instance call
- Java: MethodCall.decodeStatement
- Java: MethodCallArgumentList.validate
- parse: PrimitiveExpressionParser: named is an ordinary receiver or callee without a separate target
- parse: PrimitiveExpressionParser: parses named calls and rejects duplicate or malformed names
- parse: PrimitiveControlStatementParser: bare generic callback call starts after local initializer
- bind: primitive/PrimitiveClassPartitionBinder: static method default binds qualified property
- bind: primitive/PrimitiveClassPartitionBinder: configured static calls retain indexed getter scope
- bind: primitive/PrimitiveClassPartitionBinder: callback nested named constructor
- bind: primitive/PrimitiveClassPartitionBinder: callback collection literal projection
- bind: primitive/PrimitiveClassPartitionBinder: collection literal projection
- bind: primitive/PrimitiveClassPartitionBinder: nested constructor uses optional arity
- bind: primitive/PrimitiveClassPartitionBinder: constructor label supplies array storage
- bind: primitive/PrimitiveClassPartitionBinder: structured static labels use lexical locals
- bind: primitive/PrimitiveClassPartitionBinder: same owner static labels inside constructor operands preserve argument errors
- bind: primitive/PrimitiveClassPartitionBinder: qualified static named calls retain optional slots in both source orders
- bind: primitive/PrimitiveClassPartitionBinder: sparse static inference uses supplied slots
- ir: BoundParentEvidence: static method slots survive lowering and cannot skip required inputs
- type: OverloadResolver: exact arity outranks otherwise identical defaulted overload
- ir: BoundIR: selected call snapshots checked arguments and preserves widening through lowering
- emit: Es6CallEmitter: constructor selection preserves named and default call syntax
- emit: Es6CallEmitter: emits function and native calls in supplied argument order
- node: Es6FunctionExecution: standalone contextual callbacks and preceding defaults execute once in call order
- Open: Do out-of-order named arguments with effects retain source order when overload inference also inserts a default callback?

## Receiver chains

- README: Declaration receivers
- parse: PrimitiveExpressionParser: declaration receiver owns its parentheses before chained postfixes
- parse: PrimitiveExpressionParser: declaration receiver rejects missing member at the postfix
- parse: PrimitiveExpressionParser: optional declaration types preserve inference and reject missing local storage
- bind: primitive/PrimitiveClassPartitionBinder: if let retains immutable presence across a call in the true branch
- bind: primitive/PrimitiveClassPartitionBinder: nested listener specializes the applied instance callback before binding its body
- bind: primitive/PrimitiveClassPartitionBinder: nested callback waits for an inferred method on a captured constructed local
- bind: primitive/PrimitiveClassPartitionBinder: listener infers after adapting its fixed event name to declared String
- bind: primitive/PrimitiveClassPartitionBinder: fixed text adaptation preserves generic payload inference for emit
- bind: primitive/PrimitiveClassPartitionBinder: configured static overloads bind getters calls and binary operands in structured assertion chains
- bind: primitive/PrimitiveClassPartitionBinder: switch assignment waits for the inferred positional extension overload
- bind: primitive/PrimitiveClassPartitionBinder: condition waits for an imported predicate on a parameter field
- bind: primitive/PrimitiveClassPartitionBinder: negation waits for the imported extension predicate result
- bind: primitive/PrimitiveClassPartitionBinder: extension property calls imported method on lexical receiver
- bind: primitive/PrimitiveClassPartitionBinder: contextual instance callback preserves omitted trailing default
- bind: primitive/PrimitiveClassPartitionBinder: extension field can receive a method call
- bind: primitive/PrimitiveClassPartitionBinder: structured extension condition reads lexical receiver storage
- bind: primitive/PrimitiveClassPartitionBinder: extension getter supplies this before omitted sibling defaults
- bind: primitive/PrimitiveClassPartitionBinder: qualified extension property publishes one lexical receiver
- bind: primitive/PrimitiveClassPartitionBinder: ordinary owner import exposes public extensions with receiver and trailing defaults
- node: Es6ReceiverOverloadExecution: ordinary extension import executes default and explicit arguments
- bind: primitive/PrimitiveClassPartitionBinder: imported extension receives the guarded generic local as a static argument
- emit: Es6ExpressionEmitter: declaration values reserve storage without hoisting their initializer
- README: Named receiver calls
- parse: PrimitiveExpressionParser: rejects missing member after grouped expression
- README: Colon calls on local receivers
- Web: posts/chaining-operator: INTRODUCING THE CHAINING OPERATOR
- Java: Accessible.isChainNavigation
- parse: PrimitiveExpressionParser: colon call retains navigation intent distinct from dot
- parse: PrimitiveExpressionParser: colon follows a dotted call inside an argument
- parse: PrimitiveExpressionParser: colon after a dotted call rejects a field
- node: Es6ReceiverOverloadExecution: argument retains dotted result and invokes both methods once
- bind: primitive/PrimitiveClassPartitionBinder: colon returns retained receiver while dot returns method result
- node: Es6ReceiverOverloadExecution: colon invocation retains receiver once with dot result distinct
- Open: Does a safe chain skip a colon call's side-effecting arguments for null while retaining the original receiver otherwise?

## Callbacks, lambdas and references

- README: Constructor callback defaults
- README: Throw at the start of an implicit callback
- README: Callback boundaries inside braced members
- README: Implicit lambda statement bodies
- README: Contextual ref
- parse: PrimitiveExpressionParser: ref argument and explicit function reference keep distinct ranges
- parse: PrimitiveExpressionParser: ref followed by a numeric target fails at the number
- README: Contextual lambda references
- parse: PrimitiveExpressionParser: lambda argument is a reference beside an explicit lambda
- parse: PrimitiveExpressionParser: explicit lambda still requires an arrow after parameters
- README: Single-name arrow callbacks
- README: Applied types in explicit lambda parameters
- Web: posts/first-class-functions: HOW FIRST-CLASS FUNCTIONS WORK
- Java: lambda/LambdaExpression.decodeStatement
- parse: PrimitiveClassParser: async constructor callback retains generic storage signature
- parse: PrimitiveClassParser: constructor callback preserves inputs and default boundaries
- parse: PrimitiveClassParser: constructor callback missing return type points to equals
- parse: PrimitiveExpressionParser: single name arrow owns one generic member argument
- parse: PrimitiveExpressionParser: single name arrow keeps a braced return body
- parse: PrimitiveExpressionParser: single name arrow rejects missing bodies and nonparameter heads
- parse: PrimitiveExpressionParser: implicit callback can start with throw
- bind: primitive/PrimitiveClassPartitionBinder: implicit invocation consumes callee before argument
- bind: primitive/PrimitiveClassPartitionBinder: implicit callback method receiver keeps its parameter identity
- bind: primitive/PrimitiveClassPartitionBinder: short circuit getter preserves immutable callback receiver on continuation
- bind: primitive/PrimitiveClassPartitionBinder: guarded generic receiver supplies callback context before argument evaluation
- bind: primitive/PrimitiveExpressionBinder: single name arrow requires a matching callback contract
- bind: primitive/PrimitiveFunctionBinder: standalone contextual callback repeated default sites retain distinct captured identities
- ir: BoundIR: fallback lowers to an expression local conditional inside its original lambda
- bind: primitive/PrimitiveClassPartitionBinder: ordered mapper captures the constructor receiver
- bind: primitive/PrimitiveClassPartitionBinder: bare mapper rejects incompatible or shadowed methods
- node: Es6ReceiverOverloadExecution: bare mapper invokes the captured receiver under Node
- bind: primitive/PrimitiveClassPartitionBinder: statement callback keeps captured fields separate from this
- bind: primitive/PrimitiveClassPartitionBinder: statement callback waits for the inferred stream owner
- node: Es6ReceiverOverloadExecution: inferred stream in a statement callback executes under Node
- bind: primitive/PrimitiveClassPartitionBinder: invalid callback fields retain the precise access range
- node: Es6ReceiverOverloadExecution: async callback distinguishes captured and receiver fields under Node
- node: Es6ReceiverOverloadExecution: single name arrow receives contextual input under Node
- node: Es6LambdaExecution: capturing lambda and function reference execute under Node
- Open: Does an escaping callback with an applied parameter capture a distinct mutable local on each loop iteration?

## Async calls and postfix dollar

- README: Explicit await on async calls
- Java: annotations/AwaitAnnotation.validate
- parse: PrimitiveExpressionParser: await spans the receiver chain before binary operators
- bind: primitive/PrimitiveClassBinder: explicit await retains the selected async call and rejects sync contexts
- README: Explicit async callback blocks
- parse: PrimitiveStatementParser: async callback locals preserve name signature and source extent
- parse: PrimitiveStatementParser: invalid applied and callback locals retain syntax failures
- bind: primitive/PrimitiveControlStatementBinder: async callback storage recovers erased Object without changing implicit conversions
- driver: CompilerPackage: async local forwards an erased callback and waits for its completion
- README: Postfix dollar suffix (`$`)
- Java: annotations/AsyncAnnotation.decodeStatement
- lex: Lexer: dollar separates identifier suffix with exact adjacent ranges
- parse: PrimitiveExpressionParser: async callback keeps try catch and finally inside its own range
- parse: PrimitiveExpressionParser: callback try without a handler reports the try keyword
- bind: primitive/PrimitiveExpressionBinder: callback try checks returns and fallthrough across handlers
- parse: PrimitiveExpressionParser: async block retains callback intent and statement ranges
- parse: PrimitiveExpressionParser: incomplete async block reports observed end
- bind: primitive/PrimitiveExpressionBinder: explicit async blocks require async contracts and preserve callback ranges
- parse: PrimitiveExpressionParser: postfix dollar preserves typed call member and reference intent and ranges
- parse: PrimitiveExpressionParser: postfix dollar rejects literals duplicate suffix and missing operand
- ir: BoundIR: selected call await suppression and receiver conversion survive lowering
- node: Es6AsyncExecution: async form lowers to deterministic Promise runtime execution
- driver: Compiler: executes contextual async callback with captured default
- Open: Does source `$` on a member reference inside an async callback actually suppress awaiting and preserve rejection identity?

## Lists, arrays and indexers

- bind: primitive/PrimitiveExpressionBinder: only effect free array arguments inherit guarded parameter reads

- README: Nullable declared array arguments
- bind: primitive/PrimitiveCanonicalTextConversion: named data constructor adapts text by inherited slot across an omitted default
- bind: primitive/PrimitiveCanonicalTextConversion: generic block callback joins early interpolation with declared String
- bind: primitive/PrimitiveCanonicalTextConversion: expression and block callbacks construct declared String results
- bind: primitive/PrimitiveCanonicalTextConversion: interpolated argument constructs canonical String before lazy Object upcast
- bind: primitive/PrimitiveCanonicalTextConversion: explicit nullable structural suffix preserves array and function return boundaries
- bind: primitive/PrimitiveClassPartitionBinder: typed empty field arrays resolve the declared element and preserve native storage
- bind: primitive/PrimitiveCanonicalTextConversion: structured qualified static calls construct source text after a local argument
- README: Member reads in structured array arguments
- bind: primitive/PrimitiveCanonicalTextConversion: Object text default uses checked canonical upcast
- bind: primitive/PrimitiveCanonicalTextConversion: constructor default retains qualified static storage
- bind: primitive/PrimitiveClassPartitionBinder: inferred forwarder selects typed optional overload
- bind: primitive/PrimitiveCanonicalTextConversion: implicit instance calls construct source text
- bind: primitive/PrimitiveCanonicalTextConversion: bare field assignment constructs declared text
- bind: primitive/PrimitiveCanonicalTextConversion: field construction materializes declared text
- bind: primitive/PrimitiveCanonicalTextConversion: parent source text constructs canonical storage before nullable lift
- bind: primitive/PrimitiveCanonicalTextConversion: structured nullable text returns construct canonical storage before lift
- bind: primitive/PrimitiveClassPartitionBinder: structured array returns materialize the declared base element storage
- bind: primitive/PrimitiveCanonicalTextConversion: structured constructor arguments retain array member scope
- bind: primitive/PrimitiveClassPartitionBinder: applied member array parameters contextualize sibling elements before optional defaults
- bind: primitive/PrimitiveClassPartitionBinder: field stores materialize declared array literals and preserve native storage
- bind: primitive/PrimitiveClassPartitionBinder: constructor materializes array literals before nullable lift alongside native storage
- README: Generic indexer keys
- bind: primitive/PrimitiveClassPartitionBinder: indexed source text constructs the canonical key after substitution
- bind: primitive/PrimitiveClassPartitionBinder: generic indexer retains owner slots for key and value
- README: Braced indexer following stored fields
- README: Expression-bodied indexed assignment
- README: Indexed receiver writes
- parse: PrimitiveControlStatementParser: inline indexed assignment continues after operator but not past the value
- parse: PrimitiveControlStatementParser: missing indexed assignment value points to the operator
- parse: PrimitiveControlStatementParser: indexed receiver writes separate calls and retain nested index ranges
- parse: PrimitiveControlStatementParser: indexed member write without a value reports the operator
- README: Indexed receiver calls
- parse: PrimitiveControlStatementParser: indexed field chains ending in calls separate from decrement and each other
- parse: PrimitiveControlStatementParser: indexed receiver calls retain nested indices and following statements
- parse: PrimitiveControlStatementParser: indexed field read is not a call statement
- README: Array statement boundaries
- parse: PrimitiveControlStatementParser: indexed member writes start new statements after calls
- parse: PrimitiveControlStatementParser: bare array locals start new statements after initializers
- parse: PrimitiveControlStatementParser: indexed reads and incomplete array locals are not statement starters
- README: Nested empty array construction
- Web: docs/data-structures/lists: let myNumbers = myLetters.map(x => ((Int)x.chars[0] - 'A') + 1)
- Java: ArrayBracketOverload.decodeStatement
- Java: variables/ArrayAccess.decodeStatement
- parse: PrimitiveClassParser: uninitialized field ends before indexer
- parse: PrimitiveExpressionParser: empty nested array shorthand consumes only empty dimensions
- node: Es6ArrayOverloadExecution: indexed write returns converted value without reading it back
- Open: Does the documented List map preserve callback order and character arithmetic through an overloaded indexer?

## Scalar native vs foreign array storage

- README: Scalar-native storage syntax
- README: Native storage clear
- Java: LocalDeclaration.decodeStatement
- parse: PrimitiveClassParser: preserves scalar native parameter syntax separately from native arrays
- bind: primitive/PrimitiveClassBinder: rejects scalar native storage in direct binding
- bind: primitive/PrimitiveClassPartitionBinder: native storage shadowing and inferred aliases do not grant clear authority
- ir: BoundIR: ordinary array access retains absent provenance and rejects a different storage symbol
- ir: BoundIR: native clear requires declaration provenance and preserves element type
- ir: BoundIR: foreign storage identity survives clear lowering inside while
- node: Es6ArrayOverloadExecution: native storage shiftRight and shiftLeft execute without nullable elements
- Open: Can an escaping closure clear an aliased generic native slot without also weakening the declared element type?

## Numeric representations, masks and casts

- README: Integral bitwise AND (`&`)
- README: Numeric-family unboxing to Double
- Java: BinaryOperation.decodeStatement
- Java: Cast.decodeStatement
- type: TypeOperations: bit mask requires compatible integral operands and preserves width
- type: FloatingLiteralTyping: floating midpoint ties use retained significand parity without double rounding
- ir: BoundFloatingLiteral: canonical floating text survives recursive core collection and deferred lowering
- emit: Es6ExpressionEmitter: numeric unbox rejects unsupported projection evidence and unresolved casts for every target
- node: Es6ArrayOverloadExecution: bit masks execute with signed and unsigned results
- Open: Does a masked unsigned result boxed through a generic interface unbox to Double without sign extension?

## Strings and interpolation

- parse: PrimitiveExpressionParser: regex in operand position leaves division infix
- bind: primitive/PrimitiveClassPartitionBinder: regex literal constructs the scoped Pattern with escaped text
- bind: primitive/PrimitiveClassPartitionBinder: regex field selects the imported Pattern constructor in either order
- bind: primitive/PrimitiveClassBinder: static interpolation retains canonical field owner

- ir: BoundIR: interpolation segments require exactly one payload
- README: Escaped interpolation markers
- lex: IncrementalStringSplit: escaped open interpolation stays literal before a bracket at every split
- README: Conditional text arguments
- bind: primitive/PrimitiveCanonicalTextConversion: static text argument constructs only the selected conditional arm
- README: Nested conditional interpolation
- parse: PrimitiveExpressionParser: nested interpolation keeps quoted operands and callback braces together
- parse: PrimitiveExpressionParser: nested quoted brace cannot close a missing outer hole
- lex: IncrementalStringSplit: nested conditional interpolation stays inside one string at every split
- README: Computed String results in external JS
- bind: primitive/PrimitiveOpaqueCodeBinder: computed text selects canonical backing without unboxing other declarations
- node: Es6RepresentationExecution via execute: computed String backing renders native text once for both storage forms
- Java: Literal.decodeStatement
- lex: Lexer: preserves interpolated strings as one source ranged token
- bind: primitive/PrimitiveClassPartitionBinder: explicit generic construction publishes the applied callback result before body binding
- bind: primitive/PrimitiveClassPartitionBinder: static imports construct declared String arguments from source text
- bind: primitive/PrimitiveClassPartitionBinder: guarded field calls see the declared String result of inferred interpolation
- emit: Es6ExpressionEmitter: quoted source lexemes encode physical controls without reescaping source escapes
- node: Es6ReceiverOverloadExecution: List shaped multiline margin executes exact payload and once ordered interpolation
- driver: CompilerPackage: public package API executes unchanged production Char behavior
- driver: Compiler: package linker compiles and executes unchanged Char switch and repeat
- Open: If an awaited interpolation throws, do earlier conversions run exactly once and later segments remain unevaluated?

## Nullability, guards and conditional values

- bind: primitive/PrimitiveClassBinder: required reference returns reject null at the literal
- bind: primitive/PrimitiveClassBinder: binds null branch for nullable reference return
- bind: primitive/PrimitiveClassPartitionBinder: required reference conditional returns reject reversed and nested null leaves
- driver: CompilerPackage: static file initialization requires nullable storage and return in either source order
- driver: CompilerPackage: conditional reference returns evaluate each condition and selected branch once

- README: Consecutive safe call statements
- parse: PrimitiveControlStatementParser: consecutive safe calls keep distinct statement ranges
- parse: PrimitiveControlStatementParser: safe reads and incomplete safe paths do not start calls
- bind: primitive/PrimitiveClassBinder: safe unit calls preserve the selected effect without nullable unit
- ir: BoundIR: safe unit statements lower to one receiver and a guarded invocation
- README: Safe calls after fallback locals
- parse: PrimitiveControlStatementParser: safe receiver calls separate from fallback locals and each other
- parse: PrimitiveControlStatementParser: incomplete safe receiver path cannot end a fallback local
- README: Multiline null fallback
- parse: PrimitiveControlStatementParser: multiline fallback owns the next call and projection but not the following statement
- README: Typed declaration in an if guard
- parse: PrimitiveControlStatementParser: typed if guard owns its safe call and single return
- parse: PrimitiveControlStatementParser: typed if guard requires an initializer
- bind: primitive/PrimitiveClassPartitionBinder: typed guard checks the annotation before narrowing a nullable reference
- README: Generic/reference declaration condition guard
- README: Throwing branch in an `if` value
- Java: Accessible.checkSafeNavigation
- Java: TernaryOperation.decodeStatement
- parse: PrimitiveFunctionParser: repeated nullable parameter suffix retains diagnostic range with native modifiers
- parse: PrimitiveControlStatementParser: return if throw arm preserves the throw and operand source ranges
- bind: primitive/PrimitiveExpressionBinder: conditional null join preserves nullable type instead of erasing to Object
- type: TypeOperations: null fallback selects compatible nonnull result
- ir: BoundIR: safe call lowering retains argument local capture
- node: Es6ExceptionExecution: fallback awaits array index only for null left
- bind: primitive/PrimitiveCanonicalTextConversion: unannotated reference parameter null default must not infer nullable storage
- parser-core: Parser: parse results retain absent empty and supplied messages across constructors
- parser-core: Parser: diagnostics retain absence and reject ranges from another snapshot
- parser-core: ParseOperation: recovery accepts any spelling only when the filter is absent
- bind: primitive/PrimitiveCanonicalTextConversion: explicit nullable null defaults preserve declared method and constructor storage
- emit: Es6UnitOrchestrator: writer results distinguish empty success from absent payloads and reject inconsistent pairs
- driver: CompilerPackageReuse: clean terminal predicate rejects partial cleanup and typed failures
- driver: CompilerEvidence: partial diagnostic evidence preserves exact typed ranges without claiming completeness
- bind: primitive/PrimitiveCanonicalTextConversion: throwing absent branch proves the continuing local read
- bind: primitive/PrimitiveCanonicalTextConversion: guarded throw reads a proved local without changing storage
- bind: primitive/PrimitiveCanonicalTextConversion: nested condition captures retain immutable outer snapshots
- driver: CompilerPackage: explicit nullable local guards fallback and parameter execute absent and present paths
- driver: CompilerPackage: nullable guard cannot authorize reassigned or unguarded dereference or nonnullable argument
- driver: CompilerPackage: safe nullable callback skips null receiver arguments and evaluates live receiver once
- Open: Does a generic guard preserve false and zero through a safe callback with a throwing fallback?

## Locals, assignments and loops

- Java: annotations/FinalAnnotation.validate
- bind: primitive/PrimitiveClassPartitionBinder: immutable locals reject direct and embedded stores on while backedges

- README: Primitive local defaults
- bind: primitive/PrimitiveStatementBinder: typed primitive locals carry defaults but references reserve storage

- README: Multiline conditional casts
- parse: PrimitiveControlStatementParser: multiline nested choices keep cast call operands and stop before the next call
- parse: PrimitiveControlStatementParser: missing nested separator reports the end of the cast call
- node: Es6ReceiverOverloadExecution: nested multiline cast calls execute only the selected arm
- README: Prefix field updates
- parse: PrimitiveControlStatementParser: prefix updates separate from complete expressions but not continued operands
- bind: primitive/PrimitiveClassBinder: prefix field update retains receiver and yields stored numeric value
- bind: primitive/PrimitiveClassBinder: rejects invalid prefix update operands
- driver: CompilerPackage: prefix field updates store and return new values alongside postfix reads
- README: Qualified field postfix updates
- parse: PrimitiveControlStatementParser: member updates separate from preceding locals and following updates
- bind: primitive/PrimitiveCanonicalTextConversion: qualified postfix selects the receiver field and preserves the operand range
- node: Es6NativeExecution via executeStorage: nested Char postfix captures earlier reads and respects short circuit
- README: Inline conditional assignments
- bind: primitive/PrimitiveClassBinder: nested bare return needs no conversion in a unit method
- parse: PrimitiveControlStatementParser: inline semicolon leaves same line return in the enclosing block
- parse: PrimitiveControlStatementParser: inline semicolon cannot supply an empty body
- parse: PrimitiveControlStatementParser: inline assignment keeps conditional arms before else and the next return
- parse: PrimitiveControlStatementParser: inline conditional rejects a missing true arm at the colon
- README: Direct assignment returns
- parse: PrimitiveControlStatementParser: direct return assignment owns its target and operand
- parse: PrimitiveControlStatementParser: missing return assignment operand points at the equals sign
- bind: primitive/PrimitiveClassBinder: return assignment checks the mutable instance field before storing
- README: Multiline inline control bodies
- parse: PrimitiveControlStatementParser: inline return keeps trailing logical operators but stops at the next return
- parse: PrimitiveControlStatementParser: inline logical return reports a missing right operand
- parse: PrimitiveControlStatementParser: inline return owns nested multiline arguments but not the following local
- parse: PrimitiveControlStatementParser: inline call identifies a mismatched closer on its continuation line
- README: Qualified generic locals
- parse: FlatTypeBodyMilestoneScanner: qualified return stays pending through the opening brace
- parse: FlatTypeBodyMilestoneScanner: qualified return requires a name after the dot
- parse: PrimitiveControlStatementParser: qualified generic local separates a call from a generic factory
- parse: PrimitiveControlStatementParser: qualified local rejects empty type arguments at the closer
- bind: primitive/PrimitiveClassPartitionBinder: qualified applied type selects the imported owner and exact nested declaration
- README: Local named `native`
- parse: PrimitiveControlStatementParser: native names a cast local without selecting native storage
- parse: PrimitiveControlStatementParser: native local name does not hide malformed target annotations
- README: Native typed locals
- parse: PrimitiveControlStatementParser: native typed locals preserve scalar intent and statement boundaries
- parse: PrimitiveControlStatementParser: native local requires a complete same line type and name
- bind: primitive/PrimitiveControlStatementBinder: native Bool bridge and Flat read share the declared local
- driver: CompilerPackage: native Bool local round trips through JS and rejects unknown storage
- README: Bare typed locals
- parse: PrimitiveControlStatementParser: bare typed locals retain separate ranges and absent initializers
- parse: PrimitiveControlStatementParser: bare local requires a name on the type line
- README: Adjacent typed locals
- README: Named assignment in an if condition
- parse: PrimitiveControlStatementParser: else if owns the named store and nested callback range
- bind: primitive/PrimitiveClassBinder: if store tests the same receiver field that it writes
- README: Named assignment in a while condition
- Java: WhileLoop.decodeStatement
- Java: Assignment.decodeStatement
- parse: PrimitiveControlStatementParser: typed local starts a new statement after a negative initializer
- parse: PrimitiveControlStatementParser: while owns its named store and keeps indexed values distinct
- type: ControlFlowAnalyzer: definite assignment intersects branch predecessors
- README: Structured break
- bind: primitive/PrimitiveControlStatementBinder: while break retains loop context inside try
- bind: primitive/PrimitiveControlStatementBinder: break outside lexical loop is rejected even after nested loop
- bind: primitive/PrimitiveClassPartitionBinder: foreach continue retains its source range through cleanup
- bind: primitive/PrimitiveControlStatementBinder: nested while inside guarded foreach owns its continues
- ir: BoundIR: foreach preserves cleanup crossing continue for the loop owned latch
- driver: CompilerPackage: continue outside a loop in cleanup returns source diagnostic without artifacts
- emit: Es6StatementEmitter: emits structured continue
- node: Es6StatementExecution: parsed locals conditionals loops and returns emit and execute under Node
- Open: Does continue through finally repeat a while-condition store exactly once before the next body?

## Match, labels and fallthrough

- README: Match after an indexed initializer
- README: Locals in if initializers
- parse: PrimitiveExpressionParser: if value keeps ordered arm locals and the final value range
- parse: PrimitiveExpressionParser: if value rejects a local without a result
- bind: primitive/PrimitiveClassBinder: if initializer arms bind distinct evaluation locals
- README: Return if blocks
- parse: PrimitiveControlStatementParser: return arm leading guard leaves the multiline result call outside its body
- parse: PrimitiveControlStatementParser: return arm leading guard still requires a result
- parse: PrimitiveControlStatementParser: return if scopes locals and preserves explicit and implicit arm ranges
- parse: PrimitiveControlStatementParser: return if rejects missing results and tokens after explicit exits
- README: Partial return if
- parse: PrimitiveControlStatementParser: partial return if keeps branch returns and unmatched continuation
- parse: PrimitiveControlStatementParser: partial return if rejects empty and dangling arms
- parse: PrimitiveExpressionParser: else if value requires a final else
- parse: PrimitiveControlStatementParser: local match owns only its arms and preserves expression calls
- parse: PrimitiveControlStatementParser: local match rejects a missing result at the closing brace
- bind: primitive/PrimitiveControlStatementBinder: local match arms initialize one inferred symbol and reject incompatible results
- Java: match/Match.onStackPopped
- bind: primitive/PrimitiveControlStatementBinder: unmatched local match initializes primitive and nullable reference storage
- driver: CompilerPackage: local match executes selector once and only the chosen result
- README: Arrow return match
- README: Qualified member labels in match arms
- README: Chained-label statement match
- Java: match/Match.decodeStatement
- parse: PrimitiveControlStatementParser: return match owns selector labels and terminal arm ranges without adding a default
- parse: PrimitiveControlStatementParser: return match rejects a missing result at the closing brace
- driver: Compiler: package linker executes ordered return match arms throws and unmatched continuation
- parse: PrimitiveControlStatementParser: match separates qualified labels without splitting arrows in arguments
- parse: PrimitiveControlStatementParser: rejects incomplete chained match label
- bind: primitive/PrimitiveClassPartitionBinder: binds chained match continuation
- node: Es6StatementExecution: fallthrough executes ordered bodies without revisiting labels
- Open: Does a qualified generic label with getter effects run once when a previous arm falls through?

## Exceptions and cleanup

- Web: posts/exception-handling: FLAT'S ERROR HANDLING
- Java: exceptionhandling/Throw.decodeStatement
- parse: PrimitiveControlStatementParser: parses try catch finally throw and rejects incomplete exception control
- bind: primitive/PrimitiveExpressionBinder: conditional throw arm produces no join value and rejects invalid operands
- node: Es6ExceptionExecution via executeCatch: parsed throw catch finally executes under Node
- Open: Does a rejected async callback inside a typed catch preserve the original exception when finally returns normally?

## Target selection, external code and parameter ABI

- README: Local `external_name`
- parse: PrimitiveControlStatementParser: external local names preserve scalar array and ordinary storage
- parse: PrimitiveControlStatementParser: external local names require a complete mutable declaration
- bind: primitive/PrimitiveControlStatementBinder: external local spelling belongs to the declaration read by Flat
- ir: LoweringPass: lowering retains named local storage
- emit: Es6NativeExecution: external local names reject strict bindings even without a raw block
- README: Parameter `external_name`
- README: External comment interpolation
- Java: annotations/CommentAnnotation.decodeStatement
- parse: PrimitiveExternalStatementParser: external comment preserves adjacent projection and code span
- parse: PrimitiveExternalStatementParser: external comment requires one quoted argument
- emit: Es6StatementEmitter: required code preserves empty success and rejects diagnostics
- emit: Es6StatementEmitter: external comments escape each terminator before adjacent code
- README: External statement interpolation
- README: External callback projections
- bind: primitive/PrimitiveClassBinder: member callback infers named inputs but checks explicit types
- parse: PrimitiveExternalStatementParser: external projection preserves the arrow parameter and trailing member
- parse: PrimitiveExternalStatementParser: external arrow without a body reports the closing parenthesis
- parse: PrimitiveExternalStatementParser: external holes balance lambdas and quoted braces
- parse: PrimitiveExternalStatementParser: external holes require their own closing brace
- driver: CompilerPackage: external projection executes an implicit callback and rejects a missing member
- Web: posts/target-specific-code: WHEN DO YOU NEED TO WRITE TARGET SPECIFIC CODE?
- Web: posts/automated-api-importing: WORKING WITH EXTERNAL APIS
- Java: annotations/TargetAnnotation.targetMatches
- Java: annotations/TargetRuntimeAnnotation.currentTargetRuntime
- parse: FlatSourceTypePartitioner: excluded expressions stop before adjacent members and balance nested bodies
- parse: FlatSourceTypePartitioner: runtime guards select complementary blocks independently of target
- parse: FlatSourceTypePartitioner: missing runtime name reports the guard without dropping its body
- driver: CompilerPackage: Node selects runtime guarded blocks and rejects errors only in active members
- Java: annotations/ExternalNameAnnotation.decodeStatement
- Java: ExternalType.decodeStatement
- Java: ExternalMethodDeclaration.decodeStatement
- parse: PrimitiveClassParser: foreign prototypes retain aliases and adjacent members
- bind: primitive/PrimitiveClassBinder: foreign type names resolve only in their lexical scope
- parse: PrimitiveClassParser: unfinished foreign type preserves the following method
- driver: CompilerPackage: foreign declarations preserve selected neighbors and reject malformed prototypes
- Java: ExternalCodeBlock.decodeStatement
- lex: IncrementalExternalSplit: external local cannot consume a later else block
- lex: IncrementalExternalSplit: external receiver leaves the next test body visible at every split
- lex: IncrementalExternalSplit: external comments cannot close a block or open a quote
- driver: FlatEs6SourceCompiler: source eager constructor waits for later declaration and metadata
- parse: PrimitiveExternalStatementParser: parses target and source range
- parse: PrimitiveExternalStatementParser: parses suppressed stream member calls
- bind: primitive/PrimitiveOpaqueCodeBinder: suppressed member holes preserve the selected receiver and conversions
- parse: PrimitiveExternalStatementParser: parses nested path holes in a single call
- parse: PrimitiveExternalStatementParser: reports the CODE span for an unfinished hole
- parse: PrimitiveExternalStatementParser: external return retains the operand span inside CODE
- driver: CompilerPackage: external return constructs the declared type only inside the selected branch
- parse: PrimitiveExternalStatementParser: Future statement holes retain CODE indexes and operand locations
- parse: PrimitiveExternalStatementParser: missing assignment and throw operands point inside the opaque token
- bind: primitive/PrimitiveOpaqueCodeBinder: statement holes select mutable receiver storage and reject a shadowing local
- bind: primitive/PrimitiveOpaqueCodeBinder: indexed interpolation selects only the element owner instance field
- driver: CompilerPackage: executes indexed field interpolation
- ir: LoweringPass: external statement segments lower their operands without moving them outside the hole
- node: Es6NativeExecution: external throw stays inside the selected native branch
- bind: primitive/PrimitiveClassPartitionBinder: nested static field follows the imported root and canonical child identity
- bind: primitive/PrimitiveOpaqueCodeBinder: opaque field lookup retains instance receiver and exact overlay member identity
- ir: BoundFieldOwner: overlay field keeps member source while canonical owner survives lowering
- emit: Es6FragmentEmitter: independent fragment uses the reserved parameter spelling without capturing ordinary storage
- node: Es6NativeExecution: target annotated native call lowers and executes under Node
- driver: FlatEs6SourceCompiler: source compiler executes js target members and excludes invalid non js member
- Open: Can a JS overlay rename a parameter captured in external code without colliding with locals in a generated default helper?

## Test annotations and discovery

- Web: posts/flat-unit-testing: FLAT'S UNIT TESTING LIBRARY
- Java: annotations/TestAnnotation.validate
- parse: TestSuiteAnnotationParser: can match empty test suite
- parse: PrimitiveClassParser: throwing getter retains its fallback call until overlay selection
- parse: PrimitiveClassParser: throwing getter rejects missing operand and malformed trailing calls
- parse: PrimitiveClassParser: later line tests separate stored fields and arrow helpers
- parse: PrimitiveClassParser: test calls remain expressions and invalid test headers fail locally
- parse: PrimitiveClassParser: ordered async cases retain labels
- parse: PrimitiveClassParser: suite retains ordered references through source partitioning
- parse: PrimitiveClassParser: invalid suite and case declarations fail locally
- bind: primitive/PrimitiveClassPartitionBinder: suite rejects a non testable member before publishing its runner
- node: Es6ExceptionExecution: typed catch admits subclasses and rethrows unrelated values by identity
- bind: primitive/PrimitiveOpaqueCodeBinder: bare call holes retain receiver identity
- bind: primitive/PrimitiveOpaqueCodeBinder: bare static holes select the lexical owner
- bind: primitive/PrimitiveOpaqueCodeBinder: member holes use the lexical static field as receiver
- bind: primitive/PrimitiveOpaqueCodeBinder: external constructor calls respect local shadowing
- driver: Compiler: generated test result formats missing empty and multiline stacks without losing messages
- driver: Compiler: generated test suite awaits cases reports four results and propagates exceptions
- parse: AnnotationParser: does not parse invalid annotation
- Open: Does a missing or incompatible overlay diagnose the unresolved terminal call in the base getter at its original source range?
- Open: Are async test methods inherited through traits discovered once and failures propagated by a generated suite?

## Thread-local storage

- Web: posts/thread-local-storage: static thread_local Int threadLocal
- Java: annotations/ThreadLocalAnnotation.validate
- Gap: No Flat compiler test cited for thread-local lifetime or target admission.
- Open: Should JS reject this modifier or provide isolation across workers, and how should lazy initialization interact with that choice?
