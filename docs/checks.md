# Your own check command

After mentat changes files, it runs your project's checks and sends the errors back to be fixed, up to 3 times. It finds the usual checks for
Python and JavaScript by itself. For any other language, name the command yourself: if it has a compiler or checker, that is worth it.

- **Where:** a file `.mentat/checks` in your project, one command per line. It then replaces the checks that mentat finds by itself.
- **What fits:** a command that ends with an error code when something is wrong, prints why, and takes seconds. mentat reads only the last
  3,000 characters.
- **Approval:** mentat asks before it runs a command that it doesn't know. You can allow it for the whole project.
- **What it can't do:** a compiler finds code that isn't valid, not code that does the wrong thing. Test that yourself.

## Example: PLC code (Structured Text)

[RuSTy](https://github.com/PLC-lang/rusty) is a free compiler for IEC 61131-3 Structured Text on Linux. With its two packages from the releases
page, compiler and standard library, `.mentat/checks` is one line per file:

```
plc -c conveyor.st -o /tmp/conveyor.o --error-format=clang -i '/usr/share/plc/include/*.st'
```

Use `-c`, not `--check`: version 1.0.9 misses some errors with `--check`. Your PLC maker's own tool may still see it differently.

In our test Qwen's first try didn't compile in about 4 of 10 cases. The usual reasons were a wrong name for a timer's input, such as `T` instead
of `PT`, and a number turned into another type the wrong way. The compiler's errors fixed most of them:
[how this was tested](decisions/2026-12-28-compiler-check-plc.md).
