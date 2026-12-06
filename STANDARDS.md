<!-- orc standards: stacks=powershell,python; imports=lua.md; sha256=ff3ef91c9d804c6a86a2bba54759423c1f18a6f2f2bf85c40818bf83fef36ccd -->
# Coding standards

Builders follow the sections for the stacks they touch. Refuters check each diff against the Review checklist of every section whose stack the diff touches. The team may edit this file, but a re-apply (`tools/orc.mjs standards apply` in the setup checkout) then needs `--force`, which keeps a backup.

Contents:

- PowerShell (`powershell`)
- Python (`python`)
- Imported: lua.md

## PowerShell

Rules for PowerShell scripts, modules and manifests. PSScriptAnalyzer enforces most of the mechanical rules; Pester covers behavior. Notes marked "(5.1)" or "(7+)" concern Windows PowerShell 5.1 versus PowerShell 7.

### Tooling and formatting
- Use PSScriptAnalyzer, the static checker for scripts and modules, over the whole project with `Invoke-ScriptAnalyzer -Path . -Recurse`, and use its `Severity` setting to choose which levels (such as Error and Warning) are reported. [2][9]
- Keep rule choices in a `PSScriptAnalyzerSettings.psd1` at the repo root, which the analyzer finds when given the project root. [9]
- Suppress a rule with `SuppressMessageAttribute`, use its `Scope` and `Target` to limit the suppression, and record the reason in `Justification`. [9]
- Run the compatibility rules (`PSUseCompatibleSyntax`, `PSUseCompatibleCommands`) when a script must run on more than one PowerShell version. [9]
- Indent code consistently and avoid backtick line continuation. [3]
- State in the script's documentation which PowerShell version it targets. [3]

### Naming
- Name each function `Verb-Noun`, capitalizing every word, with the verb taken from `Get-Verb` and a singular noun. [1][4]
- Never use a synonym of an approved verb (`Remove`, not `Delete`), and avoid the reserved verbs `ForEach`, `Ping`, `Sort`, `Tee` and `Where`. [1]
- Put a short prefix at the start of the noun (`Get-AcmeConfig`) so your names are unlikely to collide with commands that ship or are written later. [4]
- Reuse the standard parameter names and casing (`ComputerName`, not `Computer` or `Server`). [4]

### Language and API usage
- Turn on strict mode with `Set-StrictMode -Version 3.0`; it makes uninitialized variables, references to missing properties and invalid array indexes errors. [5]
- Prefer a pinned version over `-Version Latest`, because the meaning of `Latest` can change in newer releases. [5]
- Declare functions with `[CmdletBinding()]` and a `param()` block, which adds the common parameters such as `-Verbose` and `-Debug`. [4][7]
- Give every parameter a type, mark required ones `[Parameter(Mandatory)]`, and validate with attributes such as `[ValidateNotNullOrEmpty()]`. [4]
- Do not give a mandatory parameter a default value; for an optional one, combine a validation attribute with a default. [4]
- Do not hardcode values that belong in parameters, such as computer names. [3][4]
- Do not use aliases (`gci`, `%`, `?`, `iex`) or positional parameters in saved code; spell out cmdlets and name parameters. [3][4]
- Give functions whose verbs change state (`Set`, `New`, `Remove`, `Update`) `[CmdletBinding(SupportsShouldProcess)]`, and call `$PSCmdlet.ShouldProcess(...)` to confirm the change. [3][7]
- Set `ConfirmImpact` only together with `SupportsShouldProcess`; the prompt appears only when the impact is at or above `$ConfirmPreference`. [7]
- Do not default a `[switch]` parameter to `$true`. [3]
- Avoid global variables and assigned variables that are never used. [3]
- Use `Write-Verbose` for progress diagnostics rather than inline comments. [4]
- Reserve `Write-Host` for text meant only for the console. [3]
- Accept pipeline input with `ValueFromPipeline` and process it in a `process` block. [4]
- (5.1 vs 7+) Do not use `??`, `??=` or `?.` in scripts that must still run on Windows PowerShell 5.1. [10]
- (5.1 vs 7+) Do not rely on cmdlets absent from PowerShell 7 (for example the `*-Transaction` and `*-EventLog` cmdlets) in cross-version scripts. [10]
- (5.1 vs 7+) Run PowerShell 7 as `pwsh` and Windows PowerShell as `powershell.exe`; the two can be installed side by side. [10]
- (5.1 vs 7+) Pass `-Encoding` explicitly when writing files that other tools or versions will read: in 5.1 `Out-File` writes UTF-16LE and `Set-Content` uses the ANSI code page, while 7 writes UTF-8 without a BOM. [12]

### Errors, logging and nulls
- Use `-ErrorAction Stop` on cmdlet calls inside `try`/`catch`, because only terminating errors are caught. [3][4]
- For calls that are not cmdlets, such as .NET methods, set `$ErrorActionPreference` to `Stop`, since `-ErrorAction` cannot be passed. [3][4]
- Avoid changing `$ErrorActionPreference` globally; a change made in a local scope reverts when that scope exits. [4][6]
- Do not leave a `catch` block empty. [3]
- Do not use `$?` or a null check as the way to detect failure. [3]
- (7+) On versions that have `$PSNativeCommandUseErrorActionPreference`, a native command's non-zero exit code raises no error by default (the variable defaults to `$false`); set it to `$true` or check `$LASTEXITCODE` after the call. [6]
- Copy `$Error[0]`, the most recent error, into your own variable before handling it. [3]

### Testing
- Write Pester tests in `*.Tests.ps1` files, grouped with `Describe` and `Context`, with each check in an `It` block that uses `Should`. [11]
- Put shared setup in `BeforeAll`, and use Pester's mocking (`Mock`) for dependencies. [11]
- Run the suite with `Invoke-Pester` from the CI build script; Pester can write test-result and code-coverage files for CI reporting. [11]
- Add comment-based help (`.SYNOPSIS`, `.PARAMETER`, `.EXAMPLE`) to every exported function. [3][4]

### Security
- Avoid `Invoke-Expression` on user-supplied input: verify a command is safe before running it, prefer predefined input options, and use the call operator `&` to run commands, which is the safer route. [3][8]
- Take credentials as a `[PSCredential]` parameter rather than separate `-Username` and `-Password` parameters, and avoid plain-text passwords. [3]
- Avoid `ConvertTo-SecureString` on plain-text input, and avoid assigning a password to a variable as a string literal (`$Password = 'string'`). [3]
- Do not initialize variables that hold API keys or credentials in a script, and do not hardcode a `-ComputerName` argument. [3]

### Review checklist
- [ ] `Invoke-ScriptAnalyzer` was run on the changed files, and each suppression is scoped and has a `Justification`.
- [ ] Every function is named `Verb-Noun` with an approved verb and a singular noun.
- [ ] Scripts enable strict mode with a pinned version, and cmdlet calls inside `try`/`catch` use `-ErrorAction Stop`.
- [ ] Functions use `[CmdletBinding()]`, typed and validated parameters, and no aliases or positional arguments.
- [ ] Functions that change state declare `SupportsShouldProcess` and call `ShouldProcess`.
- [ ] No `Invoke-Expression` on user input, no `-Password` parameters and no plain-text passwords.
- [ ] No empty `catch` blocks, and `Write-Host` is used only for console-only text.
- [ ] New logic has a Pester test, and the tests pass.
- [ ] Syntax, cmdlets and file encodings suit every PowerShell version the script claims to support.
- [ ] Exported functions have comment-based help with parameter documentation and an example.

### Sources

1. https://learn.microsoft.com/en-us/powershell/scripting/developer/cmdlet/approved-verbs-for-windows-powershell-commands
2. https://learn.microsoft.com/en-us/powershell/utility-modules/psscriptanalyzer/overview
3. https://learn.microsoft.com/en-us/powershell/utility-modules/psscriptanalyzer/rules-recommendations
4. https://learn.microsoft.com/en-us/powershell/scripting/learn/ps101/09-functions
5. https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/set-strictmode
6. https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_preference_variables
7. https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_functions_cmdletbindingattribute
8. https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/invoke-expression
9. https://learn.microsoft.com/en-us/powershell/utility-modules/psscriptanalyzer/using-scriptanalyzer
10. https://learn.microsoft.com/en-us/powershell/scripting/whats-new/differences-from-windows-powershell
11. https://pester.dev/docs/quick-start
12. https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_character_encoding

Reviewed 2026-11-18.

## Python

Style follows PEP 8 and PEP 257. Ruff (lint and format) enforces the mechanical parts, mypy checks types, and pytest runs the tests.

### Tooling and formatting
- Keep tool settings in `pyproject.toml` (or `ruff.toml`); the closest config file to a source file wins. [3]
- Format with `ruff format` and lint with `ruff check`; `ruff format --check` verifies formatting without rewriting files. [3][4]
- Sort imports with `ruff check --select I --fix` before formatting, because the formatter does not sort them. [4]
- Use the formatter's line length (88 for Ruff) unless the repo's config says otherwise; PEP 8 itself says 79 for code and 72 for comments and docstrings. [1][3]
- Indent with 4 spaces, never mix tabs and spaces, and leave no trailing whitespace. [1]
- Put imports at the top of the file in three groups (standard library, third party, local) separated by blank lines. [1]
- Import each module on its own line and never use `from x import *`. [1]
- Declare project metadata in `[project]` (`name`, `version`, `requires-python`, `dependencies`) and name the build backend under `[build-system]`. [7]
- Declare development-only dependencies (testing, linting) in `[dependency-groups]`; keep `optional-dependencies` for extras that add a feature to the package. [7]
- Keep the virtual environment out of version control, and recreate it from the requirements instead of copying it. [8]

### Naming
- Use `snake_case` for functions, methods and variables, `CapWords` for classes, and `UPPER_SNAKE_CASE` for constants. [1]
- Keep acronyms fully capitalised inside CapWords names (`HTTPServerError`). [1]
- End exception class names with `Error` when they signal an error. [1]
- Never use `l`, `O` or `I` as a single-character name. [1]
- Name the first parameter `self` for instance methods and `cls` for class methods. [1]
- Prefix non-public names with one underscore; append an underscore to dodge a keyword (`class_`). [1]

### Language and API usage
- Run mypy with `--strict` (or at least `--disallow-untyped-defs`) so function definitions without annotations are reported. [5]
- Write `X | None` instead of `Optional[X]`, and `list[int]` / `dict[str, int]` instead of `typing.List` / `typing.Dict`. [6]
- Do not give a parameter `Optional` just because it has a default; use `arg: int = 0`. [6]
- Annotate parameters with abstract collection types (`Sequence`, `Mapping`, `Iterable` from `collections.abc`) rather than `list` or `dict`. [6]
- Annotate a value that may be of any type with `object`, which stays type-safe, and keep `Any` for values you deliberately leave dynamically typed. [6]
- Model dicts with fixed keys as a `TypedDict` rather than an untyped `dict`. [6]
- Remove `# type: ignore` comments that are no longer needed; `--strict` includes `--warn-unused-ignores`, which reports them. [5]
- Compare to `None` with `is` / `is not`, and never compare booleans with `== True`. [1]
- Use `isinstance()` for type checks, and test empty sequences by truthiness rather than `len()`. [1]
- Use `startswith()` / `endswith()` instead of slicing to test prefixes and suffixes. [1]
- If any `return` yields a value, make every `return` (and a reachable function end) return explicitly, using `return None` where needed. [1]
- Open files, locks and other resources with `with`, which runs the cleanup even when the block raises. [1][16]
- Join paths with the `/` operator of `pathlib.Path`, which does what `os.path.join()` does; pass `encoding=` to `read_text()` and create directories with `mkdir(parents=True, exist_ok=True)`. [9]
- Give every module and public class, function and method a docstring in triple double quotes. [1][2]
- Start a docstring with a one-line imperative summary ending in a period; in multi-line docstrings put a blank line after it and the closing quotes on their own line. [2]
- Document arguments, return value, side effects and raised exceptions in function docstrings, using the exact parameter names. [2]
- Use inline comments with two spaces before `#` and one after, and wrap long lines in parentheses rather than backslashes. [1]

### Errors, logging and nulls
- Never write a bare `except:`; name the specific exceptions you handle, and write `except Exception:` when you must catch every program error. [1]
- Keep each `try` body to the minimum code that can raise the handled error. [1]
- Chain with `raise NewError(...) from err` when translating an exception. [1]
- Derive custom exceptions from `Exception`, not `BaseException`. [1]
- Avoid `return`, `break` or `continue` inside `finally`, since they discard an active exception. [1][16]
- Get a logger with `logging.getLogger(__name__)` in each module instead of logging through the root logger. [10]
- Pass log arguments lazily (`logger.info("loaded %s", name)`), not pre-built f-strings. [10]
- Log caught errors with `logger.exception(...)` and only inside an `except` block. [10]
- Libraries attach only a `NullHandler`; handler and level configuration belongs to the application entry point. [10]

### Testing
- Write tests with pytest and plain `assert`; pytest shows the compared values when one fails. [11]
- Assert exceptions with `with pytest.raises(X, match=...)`, and note it also accepts subclasses of `X`. [11]
- Compare floats with `pytest.approx` rather than hand-written tolerances. [11]
- Name test files `test_*.py` or `*_test.py`, functions `test_*`, and classes `Test*` without an `__init__`. [12]
- Prefer a `src/` layout, which lets tests run against an installed copy of the package; tests may live in a `tests/` directory outside the application code. [12]
- Run tests inside the project's virtual environment against an editable or installed copy of the package. [12]

### Security
- Do not load pickled data from an untrusted origin: crafted input can run arbitrary code while it is being loaded. A format such as `json` does not carry that risk. [14]
- Run external commands with `subprocess.run([...])` and an argument list, adding `check=True` to raise on failure and `timeout=` to bound the wait; leave `shell=True` off to avoid shell injection. [13]
- If `shell=True` is unavoidable, quote every interpolated value yourself; `shlex.quote()` can do this on the platforms it supports. [13]
- Bind SQL values with placeholders (`?` or `:name`), never with f-strings, `%` or `.format()`. [15]
- Remember a `sqlite3` connection used in `with` commits or rolls back but does not close; close it or wrap it in `contextlib.closing`. [15]

### Review checklist
- [ ] `ruff check` and `ruff format --check` pass with the repo's config, and imports are sorted. [3][4]
- [ ] mypy passes under `--strict` or `--disallow-untyped-defs`, with no unneeded `# type: ignore`. [5]
- [ ] No bare `except:`, no swallowed exceptions, and translated exceptions use `raise ... from`. [1]
- [ ] Files and locks are opened with `with`. [16]
- [ ] Paths are joined with `pathlib.Path` and `/`, and `read_text()` calls pass `encoding`. [9]
- [ ] Logging uses a module logger with lazy arguments rather than the root logger. [10]
- [ ] No `pickle` on untrusted data, no `shell=True` with interpolated input, and SQL uses placeholders. [13][14][15]
- [ ] Public names have docstrings, and `None` is compared with `is`. [1][2]
- [ ] New behavior has pytest tests, and exception paths use `pytest.raises`. [11]
- [ ] Development-only dependencies land in `[dependency-groups]`, and no virtual environment is committed. [7][8]

### Sources

1. https://peps.python.org/pep-0008/
2. https://peps.python.org/pep-0257/
3. https://docs.astral.sh/ruff/configuration/
4. https://docs.astral.sh/ruff/formatter/
5. https://mypy.readthedocs.io/en/stable/command_line.html
6. https://docs.python.org/3/library/typing.html
7. https://packaging.python.org/en/latest/guides/writing-pyproject-toml/
8. https://docs.python.org/3/library/venv.html
9. https://docs.python.org/3/library/pathlib.html
10. https://docs.python.org/3/howto/logging.html
11. https://docs.pytest.org/en/stable/how-to/assert.html
12. https://docs.pytest.org/en/stable/explanation/goodpractices.html
13. https://docs.python.org/3/library/subprocess.html
14. https://docs.python.org/3/library/pickle.html
15. https://docs.python.org/3/library/sqlite3.html
16. https://docs.python.org/3/reference/compound_stmts.html

Reviewed 2026-11-18.

## Imported: lua.md

## Lua (5.2 semantics, MoonSharp and LuaCs)

Rules for Lua scripts run by the MoonSharp interpreter, including mods loaded through LuaCs for Barotrauma (scripts in `Lua/Autorun`). luacheck enforces the mechanical rules; the interpreter is close to Lua 5.2, so write to 5.2, not 5.4.

### Tooling and formatting
- Run luacheck over the scripts, and keep them passing with default settings or with a `.luacheckrc` that records each deliberate exception. [4][5][7]
- List engine-provided globals (such as `Hook`, `Game`, `CLIENT` and `SERVER`) under `read_globals` in `.luacheckrc`, so warnings 111 to 113 about undefined globals keep catching real leaks. [4][5]
- Remove unused locals, arguments and loop variables (warnings 211 to 213); name an intentionally ignored loop variable `_`. [4][6][7]
- Indent with spaces, never tabs and never a mix. [6][7]
- State the formatter's indent width and string-quote style as the repo's choice, because the two style guides differ (2 or 3 spaces, single or double quotes): follow the repo's formatter config, and keep one style per file. [6][7]
- Use LF line endings. [7]

### Naming
- Use `snake_case` for local variables, functions and methods, unless the repo's existing convention says otherwise. [6][7]
- Reserve `UPPER_CASE` for true constants, and do not begin an uppercase name with an underscore. [7]
- Prefix functions that return a boolean with `is_` or `has_`. [6][7]
- Never name a parameter `arg`. [6]
- Name a module's file after the module, and name the method receiver `self`. [6]

### Language and API usage
- Declare every variable with `local`; an undeclared assignment creates a global that every other script can see. [4][6][7]
- Declare a variable close to its first use, and write `local function name()` rather than `local name = function()`. [6][7]
- Write for Lua 5.2: the 5.2 manual has no `//` operator, bitwise operators or integer subtype, and MoonSharp reports 99% compatibility with 5.2. Do not use `//`, `<const>` or `<close>`, which the 5.4 manual adds. [1][3][13]
- Do not rely on weak tables (`__mode`); MoonSharp does not support them. [2][3]
- Treat MoonSharp's own additions (the `|x| x + 1` lambda shorthand, `string.startsWith`, `string.contains`) as non-portable, and use them only in code that will never run on reference Lua. [2]
- Iterate with an explicit `pairs` or `ipairs`; in MoonSharp a bare `for ... in` over a table yields its values, not its keys. [2]
- Do not take `#` of a table that has holes; its length is only defined for a sequence, so keep a separate count field if `nil` can appear. [1][6]
- Build a table in one constructor, with a trailing comma on every field, using `key =` syntax for identifier keys and dot access for known fields. [7]
- Share code between files with `require` and a dotted path, which runs a file once and returns its cached result. [8]
- Give `require` a unique path such as `"AuthorName.ModName.Script"`; a bare `"Script"` can resolve to a file in a different enabled mod. [8]
- Put scripts that must run only while the mod is enabled in `Lua/Autorun`; `ForcedAutorun` runs even when the mod is disabled. [8]
- Expose at most one global table named after the mod, and keep everything else `local`; prefer returning values through `require` over cross-file globals. [8]
- Write Autorun top-level code so that running it again (`cl_reloadlua` on a client or in single player, `reloadlua` on a server, re-executes every script) does not duplicate hooks or state. [8]

### Hooks and patches (LuaCs)
- Register events with `Hook.Add(eventName, hookName, func)`; event names are case-insensitive, so use one spelling throughout. [9][12]
- Use `Hook.Patch` for patching game methods; `Hook.HookMethod` is deprecated. [12]
- Pass the optional `identifier` to `Hook.Patch` (unique per patched method), and keep it so `Hook.RemovePatch` can remove the patch later. [12]
- Name the class fully qualified (`"Barotrauma.Character"`), and pass `parameterTypes` to choose one overload; write an `out` parameter as `"out System.Single"`. [9][12]
- Give a patch callback the signature `function(instance, ptable)`; read parameters from `ptable` by parameter name. [9][12]
- Use `Hook.HookMethodType.After` to observe a call, and `Before` only to change arguments or skip the original; `Before` is the default. [9][12]
- Skip the original method only with `ptable.PreventExecution = true`, and say why in a comment. [9]
- Return nothing from a patch callback unless you mean to override the result: any returned value, even `nil`, replaces the original return value. [9]
- Keep patches few and narrow, because patching can be unstable depending on the method. [9]
- Gate side-specific code on the `CLIENT` and `SERVER` globals; `CLIENT` is also true in singleplayer, so test `Game.IsSingleplayer` (or `Game.IsMultiplayer`) when singleplayer matters. [10]

### Errors, logging and nulls
- Wrap calls that may raise (such as a `require` of an optional third-party script) in `pcall`, and check its first result before using the second. [1][8]
- Guard a value against `nil` before indexing it; indexing `nil` is the cause of "attempt to index a nil value". [11]
- Never pass `nil` to a C# method that expects an object; it surfaces as a `NullReferenceException` from the game code. [11]
- Call instance members on an instance, not on the static class table (`Item.ItemList[1].Drop()`, not `Item.Drop()`). [11]
- Read only fields that exist on a C# type; a missing field raises "Cannot access field" on userdata. [11]
- Return early on invalid input rather than nesting the main path. [6]

### Testing
- After each change, run `cl_reloadlua` (single player or client) or `reloadlua` (server) in the game console and confirm the console shows no `[LUA ERROR]` lines. [8][11]
- Try a short snippet with the `cl_lua` console command (single player or client; `lua` on a server) before putting it in a file. [8]

### Security
- Load chunks you did not write with `loadsafe` or `loadfilesafe`, which default to a sandboxed environment, not with `load`. [2]
- Do not `require` or `dofile` a path built from untrusted input, since `require` searches every enabled mod. [8]

### Review checklist
- [ ] luacheck passes on the changed files, and any new `.luacheckrc` exception is recorded with a reason.
- [ ] Every variable is declared `local`, and engine globals are declared as read-only in `.luacheckrc`.
- [ ] No Lua 5.3 or 5.4 syntax (`//`, bitwise operators, `<const>`, `<close>`) and no weak tables.
- [ ] Loops use explicit `pairs` or `ipairs`, and no `#` is applied to a table that can have holes.
- [ ] `require` paths are unique to the mod, and `Autorun` versus `ForcedAutorun` is chosen on purpose.
- [ ] Each `Hook.Patch` names a fully qualified class, passes `parameterTypes` for overloaded methods, and has an `identifier`.
- [ ] Patch callbacks return a value only when they mean to replace the original result, and `PreventExecution` is justified.
- [ ] Code that differs between client and server is gated on `CLIENT`, `SERVER` or `Game.IsSingleplayer`.
- [ ] Re-running the script through `cl_reloadlua` / `reloadlua` does not register duplicate hooks or accumulate state.
- [ ] Risky calls (optional `require`, C# calls that can receive `nil`) are guarded or wrapped in `pcall`.

### Sources

1. https://www.lua.org/manual/5.2/manual.html
2. https://www.moonsharp.org/moonluadifferences.html
3. https://github.com/moonsharp-devs/moonsharp
4. https://luacheck.readthedocs.io/en/stable/warnings.html
5. https://luacheck.readthedocs.io/en/stable/config.html
6. https://github.com/Olivine-Labs/lua-style-guide
7. https://github.com/luarocks/lua-style-guide
8. https://evilfactory.github.io/LuaCsForBarotrauma/lua-docs/manual/getting-started/
9. https://evilfactory.github.io/LuaCsForBarotrauma/lua-docs/manual/how-to-use-hooks/
10. https://evilfactory.github.io/LuaCsForBarotrauma/lua-docs/manual/networking/
11. https://evilfactory.github.io/LuaCsForBarotrauma/lua-docs/manual/common-questions/
12. https://evilfactory.github.io/LuaCsForBarotrauma/lua-docs/code/hook/
13. https://www.lua.org/manual/5.4/manual.html

Reviewed 2026-12-03.
