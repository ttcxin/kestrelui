"""Command-line option declarations and parsing."""

from enum import IntEnum, IntFlag
from pathlib import Path
import sys
import textwrap

from .application import QCoreApplication


class QCommandLineOption:
    """Declare the aliases, help text and optional value of a command-line option."""

    class Flag(IntFlag):
        """Option behavior flags."""

        HiddenFromHelp = 1
        ShortOptionStyle = 2

    Flags = Flag
    HiddenFromHelp, ShortOptionStyle = Flag

    def __init__(self, names, description="", valueName="", defaultValue=""):
        self._flags = self.Flags(0)
        if isinstance(names, QCommandLineOption):
            self._names, self._description, self._value_name = names._names, names._description, names._value_name
            self._defaults, self._flags = names._defaults.copy(), names._flags
        else:
            self._names = (names,) if isinstance(names, str) else tuple(names)
            self._description = description
            self._value_name = valueName
            self.setDefaultValue(defaultValue)

    def names(self):
        """Return all accepted aliases."""
        return list(self._names)

    def description(self):
        """Return the help description."""
        return self._description

    def setDescription(self, description):
        """Set the help description."""
        self._description = description

    def valueName(self):
        """Return the argument label, empty for flags."""
        return self._value_name

    def setValueName(self, name):
        """Set the argument label and mark the option as value-taking when nonempty."""
        self._value_name = name

    def defaultValues(self):
        """Return fallback argument values."""
        return self._defaults.copy()

    def setDefaultValue(self, defaultValue):
        """Set one fallback value, with an empty string clearing defaults."""
        self._defaults = [defaultValue] if defaultValue else []

    def setDefaultValues(self, defaultValues):
        """Set the full list of fallback argument values."""
        self._defaults = list(defaultValues)

    def flags(self):
        """Return the option flags."""
        return self._flags

    def setFlags(self, flags):
        """Set the option flags."""
        self._flags = self.Flags(flags)


class QCommandLineParser:
    """Parse Qt-style short flags, long options and positional arguments."""

    class SingleDashWordOptionMode(IntEnum):
        """Interpret a multi-character word prefixed by one dash."""

        ParseAsCompactedShortOptions = 0
        ParseAsLongOptions = 1

    ParseAsCompactedShortOptions, ParseAsLongOptions = SingleDashWordOptionMode

    class OptionsAfterPositionalArgumentsMode(IntEnum):
        """Control whether switches may follow positional arguments."""

        ParseAsOptions = 0
        ParseAsPositionalArguments = 1

    ParseAsOptions, ParseAsPositionalArguments = OptionsAfterPositionalArgumentsMode

    def __init__(self):
        self._mode = self.ParseAsCompactedShortOptions
        self._after_positional = self.ParseAsOptions
        self._options = {}
        self._definitions = []
        self._description = ""
        self._positional_definitions = []
        self._help = self._version = None
        self._executable = ""
        self._reset()

    def _reset(self):
        self._parsed = {}
        self._passed = []
        self._positionals = []
        self._unknown = []
        self._error = ""

    def addOption(self, option):
        """Register an option, returning False on invalid or duplicate names."""
        option = QCommandLineOption(option)
        names = option.names()
        if (not names or len(set(names)) != len(names) or
                any(not name or name.startswith("-") or "=" in name or name in self._options for name in names)):
            return False
        self._definitions.append(option)
        self._options.update(dict.fromkeys(names, option))
        return True

    def addOptions(self, options):
        """Register each option and report whether all registrations succeeded."""
        statuses = [self.addOption(option) for option in options]
        return all(statuses)

    def addHelpOption(self):
        """Register the built-in help option."""
        option = QCommandLineOption(["h", "help"], "Show this help.")
        if self.addOption(option):
            self._help = "help"
        return option

    def addVersionOption(self):
        """Register the built-in version option."""
        option = QCommandLineOption(["v", "version"], "Show version information.")
        if self.addOption(option):
            self._version = "version"
        return option

    def setApplicationDescription(self, description):
        """Set the description shown in help."""
        self._description = description

    def applicationDescription(self):
        """Return the description shown in help."""
        return self._description

    def addPositionalArgument(self, name, description, syntax=""):
        """Describe a positional argument without imposing validation."""
        self._positional_definitions.append((name, description, syntax or name))

    def clearPositionalArguments(self):
        """Remove positional argument definitions from help."""
        self._positional_definitions.clear()

    def setSingleDashWordOptionMode(self, mode):
        """Select how tokens with one dash and multiple characters are parsed."""
        self._mode = self.SingleDashWordOptionMode(mode)

    def setOptionsAfterPositionalArgumentsMode(self, mode):
        """Select how switches following a positional argument are parsed."""
        self._after_positional = self.OptionsAfterPositionalArgumentsMode(mode)

    def _record(self, name, value, rest):
        option = self._options.get(name)
        if option is None:
            self._unknown.append(name)
            return
        self._passed.append(name)
        items = self._parsed.setdefault(option, [])
        if option.valueName():
            if value is None:
                value = next(rest, None)
            if value is None:
                self._error = f"Missing value after '{name}'."
            else:
                items.append(value)
        elif value is not None:
            self._error = f"Unexpected value after '{name}'."

    def parse(self, arguments):
        """Parse arguments including argv[0], retaining errors for inspection."""
        self._reset()
        rest = iter(arguments)
        self._executable = next(rest, "")
        if not self._executable:
            self._error = "The argument list must start with the executable."
            return False
        options = True
        for token in rest:
            if options and token == "--":
                options = False
            elif not options or token == "-" or not token.startswith("-"):
                self._positionals.append(token)
                if self._after_positional == self.ParseAsPositionalArguments:
                    options = False
            elif token.startswith("--"):
                name, sep, value = token[2:].partition("=")
                self._record(name, value if sep else None, rest)
            else:
                word = token[1:]
                first = self._options.get(word[0])
                as_short = first is not None and first.flags() & QCommandLineOption.ShortOptionStyle
                if self._mode == self.ParseAsLongOptions and not as_short:
                    name, sep, value = word.partition("=")
                    self._record(name, value if sep else None, rest)
                    continue
                for index, name in enumerate(word):
                    option = self._options.get(name)
                    tail = word[index + 1:]
                    if (option is not None and option.valueName()) or tail.startswith("="):
                        self._record(name, (tail[1:] if tail.startswith("=") else tail) if tail else None, rest)
                        break
                    self._record(name, None, rest)
        if self._unknown:
            label = "Unknown option" if len(self._unknown) == 1 else "Unknown options"
            self._error = f"{label}: {', '.join(self._unknown)}."
        return not self._error

    def process(self, args):
        """Parse an app or argv list and handle built-in actions with SystemExit."""
        arguments = args.arguments() if hasattr(args, "arguments") else args
        if not self.parse(arguments):
            print(self.errorText(), file=sys.stderr)
            raise SystemExit(1)
        if self._help and self.isSet(self._help):
            self.showHelp()
        if self._version and self.isSet(self._version):
            self.showVersion()

    def errorText(self):
        """Return the error from the most recent parse."""
        return self._error

    def _option(self, option):
        names = option.names() if isinstance(option, QCommandLineOption) else [option]
        return next((self._options[name] for name in names if name in self._options), None)

    def isSet(self, name):
        """Return whether any alias of the option was explicitly supplied."""
        return self._option(name) in self._parsed

    def value(self, name):
        """Return the last value or an empty string."""
        values = self.values(name)
        return values[-1] if values else ""

    def values(self, name):
        """Return the supplied values or the option's defaults."""
        option = self._option(name)
        return self._parsed.get(option, option.defaultValues()).copy() if option else []

    def optionNames(self):
        """Return the actual aliases passed on the command line."""
        return self._passed.copy()

    def positionalArguments(self):
        """Return the positional tokens, excluding argv[0]."""
        return self._positionals.copy()

    def unknownOptionNames(self):
        """Return the unregistered aliases seen during parsing."""
        return self._unknown.copy()

    def helpText(self):
        """Build usage and aligned option and argument descriptions."""
        executable = self._executable or QCoreApplication.applicationName() or Path(sys.argv[0]).name
        usage = ["Usage:", executable]
        if self._definitions:
            usage.append("[options]")
        usage.extend(row[2] for row in self._positional_definitions)
        lines = [" ".join(usage)]
        if self._description:
            lines.append(self._description)
        options = []
        for option in self._definitions:
            if option.flags() & QCommandLineOption.HiddenFromHelp:
                continue
            aliases = ", ".join(("-" if len(name) == 1 else "--") + name for name in option.names())
            if option.valueName():
                aliases += f" <{option.valueName()}>"
            options.append((aliases, option.description()))
        for heading, rows in (("Options:", options), ("Arguments:", [(n, d) for n, d, _ in self._positional_definitions])):
            if not rows:
                continue
            lines.extend(("", heading))
            width = min(max(len(name) for name, _ in rows), 34)
            indent = " " * (width + 4)
            for name, description in rows:
                prefix = f"  {name:<{width}}  "
                if len(name) > width:
                    lines.append("  " + name)
                    prefix = indent
                lines.append(textwrap.fill(description, width=79, initial_indent=prefix,
                                           subsequent_indent=indent) if description else prefix.rstrip())
        return "\n".join(lines) + "\n"

    def showHelp(self, exitCode=0):
        """Print help and exit with the requested status."""
        print(self.helpText(), end="")
        raise SystemExit(exitCode)

    def showVersion(self):
        """Print application name and version and exit successfully."""
        name = QCoreApplication.applicationName() or self._executable
        version = QCoreApplication.applicationVersion()
        print(f"{name} {version}".rstrip())
        raise SystemExit(0)
