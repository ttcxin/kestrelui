"""Command-line parsing, logging and portable utility values."""

import platform
import struct
import sys
import uuid

import pytest

import kestrelui
import kestrelui.QtCore as core
from kestrelui.QtCore import (
    QCommandLineOption, QCommandLineParser, QLibraryInfo, QLoggingCategory, QMessageLogContext,
    QOperatingSystemVersion, QRandomGenerator, QSysInfo, QT_VERSION, QtMsgType, QUuid, QVersionNumber,
    qCritical, qDebug, qFatal, qInfo, qInstallMessageHandler, qSetMessagePattern, qWarning,
)


def _parser():
    parser = QCommandLineParser()
    for option in (QCommandLineOption(["a", "all"]), QCommandLineOption("b"),
                   QCommandLineOption(["o", "output"], "Write to a file.", "path", "stdout")):
        assert parser.addOption(option)
    return parser


@pytest.mark.parametrize("argv,ok,seen,values,positional,unknown", (
    ([], True, [], ["stdout"], [], []),
    (["-ab"], True, ["a", "b"], ["stdout"], [], []),
    (["--all", "-b"], True, ["all", "b"], ["stdout"], [], []),
    (["--output=input.txt"], True, ["output"], ["input.txt"], [], []),
    (["-o", "text"], True, ["o"], ["text"], [], []),
    (["-ob"], True, ["o"], ["b"], [], []),
    (["-ao=a"], True, ["a", "o"], ["a"], [], []),
    (["--output=", "-o", "out"], True, ["output", "o"], ["", "out"], [], []),
    (["item", "-a", "-"], True, ["a"], ["stdout"], ["item", "-"], []),
    (["--", "--all", "-b"], True, [], ["stdout"], ["--all", "-b"], []),
    (["--missing", "-z", "-a"], False, ["a"], ["stdout"], [], ["missing", "z"]),
    (["-o"], False, ["o"], [], [], []),
    (["--all=yes"], False, ["all"], ["stdout"], [], []),
    (["--output", "-7"], True, ["output"], ["-7"], [], []),
))
def test_parser_argv(argv, ok, seen, values, positional, unknown):
    """Parsing retains aliases, repeated arguments, unknown names and terminators."""
    parser = _parser()
    assert parser.parse(["cli", *argv]) is ok
    assert parser.optionNames() == seen
    assert parser.values("output") == values
    assert parser.positionalArguments() == positional
    assert parser.unknownOptionNames() == unknown
    assert parser.isSet("all") == bool({"all", "a"} & set(seen))
    assert bool(parser.errorText()) is (not ok)


def test_command_parser_modes():
    """Long single-dash options, short-style overrides and positional mode compose."""
    parser = _parser()
    parser.setSingleDashWordOptionMode(QCommandLineParser.ParseAsLongOptions)
    flag = QCommandLineOption("x", valueName="value")
    flag.setFlags(QCommandLineOption.ShortOptionStyle)
    assert parser.addOption(flag)
    assert parser.parse(["cli", "-output=y", "-xz"])
    assert parser.value("o") == "y" and parser.value(flag) == "z"
    assert not parser.addOption(QCommandLineOption(["a", "duplicate"]))
    parser.setOptionsAfterPositionalArgumentsMode(QCommandLineParser.ParseAsPositionalArguments)
    assert parser.parse(["cli", "file", "-all"])
    assert parser.positionalArguments() == ["file", "-all"]
    assert not parser.isSet("all")


def test_parser_process_and_help(app, capsys):
    """Process accepts an app, and built-ins print help and version."""
    parser = _parser()
    parser.addOption(QCommandLineOption("flag"))
    parser.addHelpOption()
    parser.addVersionOption()
    parser.setApplicationDescription("Convert text.")
    parser.addPositionalArgument("source", "Read from the source.", "[source]")
    parser.process(app)
    assert parser.isSet("flag")
    with pytest.raises(SystemExit, match="^0$"):
        parser.process(["cli", "--help"])
    assert "Usage: cli" in capsys.readouterr().out
    help_text = parser.helpText()
    assert all(text in help_text for text in ("[source]", "Convert text.", "-o, --output <path>",
                                                "--version", "--help", "Read from the source."))
    with pytest.raises(SystemExit, match="^0$"):
        parser.process(["cli", "--version"])
    assert capsys.readouterr().out
    with pytest.raises(SystemExit, match="^1$"):
        parser.process(["cli", "--missing"])
    assert "missing" in capsys.readouterr().err


@pytest.fixture
def logging_state():
    """Isolate process-wide logging configuration."""
    old = qInstallMessageHandler(None)
    QLoggingCategory.setFilterRules("")
    yield
    qInstallMessageHandler(old)
    qSetMessagePattern("%{message}")
    QLoggingCategory.setFilterRules("")


@pytest.mark.parametrize("log,type_", (
    (qDebug, QtMsgType.QtDebugMsg), (qInfo, QtMsgType.QtInfoMsg),
    (qWarning, QtMsgType.QtWarningMsg), (qCritical, QtMsgType.QtCriticalMsg),
))
def test_logging_handler(logging_state, log, type_):
    """Handlers receive typed context and unformatted text."""
    messages = []
    qInstallMessageHandler(lambda level, context, text: messages.append((level, context, text)))
    log("message", QLoggingCategory("kestrel.test"))
    level, context, text = messages.pop()
    assert level is type_ and text == "message"
    assert isinstance(context, QMessageLogContext)
    assert context.category == "kestrel.test"
    assert context.function == "test_logging_handler" and context.line > 0
    assert context.file.endswith("test_p7_utilities.py")


def test_logging_rules_and_pattern(logging_state, capsys):
    """Wildcard rules, per-level toggles and formatting apply to live categories."""
    cat = QLoggingCategory("kestrel.net")
    qSetMessagePattern("[%{type}] %{category} %{message}")
    QLoggingCategory.setFilterRules("*.debug=false\nkestrel.*.info=false\nkestrel.net.warning=true")
    assert not cat.isDebugEnabled() and not cat.isInfoEnabled() and cat.isWarningEnabled()
    qDebug(cat, "hidden")
    qWarning(cat, "%{type}")
    assert capsys.readouterr().err == "[warning] kestrel.net %{type}\n"
    cat.setEnabled(QtMsgType.QtDebugMsg, True)
    qDebug("shown", cat)
    assert capsys.readouterr().err == "[debug] kestrel.net shown\n"


def test_fatal_always_terminates(logging_state, monkeypatch):
    """Fatal messages reach the handler before triggering process termination."""
    from kestrelui.core import logging

    emitted = []
    qInstallMessageHandler(lambda level, context, text: emitted.append((level, context.category, text)))
    QLoggingCategory.setFilterRules("*=false")

    def abort():
        raise SystemExit(99)

    monkeypatch.setattr(logging.os, "abort", abort)
    with pytest.raises(SystemExit, match="^99$"):
        qFatal("fatal", "kestrel.test")
    assert emitted == [(QtMsgType.QtFatalMsg, "kestrel.test", "fatal")]


@pytest.mark.parametrize("source,variant,version", (
    ("00000000-0000-0000-0000-000000000000", QUuid.VarUnknown, QUuid.VerUnknown),
    ("12787654-1234-1000-0000-000000000001", QUuid.NCS, QUuid.VerUnknown),
    ("12787654-1234-1000-8000-000000000001", QUuid.DCE, QUuid.Time),
    ("12787654-1234-2000-9000-000000000001", QUuid.DCE, QUuid.EmbeddedPOSIX),
    ("12787654-1234-3000-a000-000000000001", QUuid.DCE, QUuid.Md5),
    ("12787654-1234-4000-b000-000000000001", QUuid.DCE, QUuid.Random),
    ("12787654-1234-5000-8000-000000000001", QUuid.DCE, QUuid.Sha1),
    ("12787654-1234-6000-c000-000000000001", QUuid.Microsoft, QUuid.VerUnknown),
    ("12787654-1234-7000-e000-000000000001", QUuid.Reserved, QUuid.VerUnknown),
))
def test_uuid_layout(source, variant, version):
    """UUID formatting and binary conversions preserve variant/version fields."""
    value = QUuid.fromString("{" + source + "}")
    assert value.toString(QUuid.WithoutBraces) == source
    assert value.toString(QUuid.Id128) == source.replace("-", "")
    assert value.toByteArray() == ("{" + source + "}").encode()
    assert QUuid.fromRfc4122(value.toRfc4122()) == value
    assert hash(QUuid.fromRfc4122(value.toRfc4122())) == hash(value)
    assert value.variant() == variant and value.version() == version


@pytest.mark.parametrize("name", ("python.org", "kestrel.example", "日本語", b"\x00", b""))
def test_name_based_uuid(name):
    """Text uses UTF-8 and binary names are used as supplied."""
    ns = QUuid(uuid.NAMESPACE_DNS)
    v3 = QUuid.createUuidV3(ns, name)
    v5 = QUuid.createUuidV5(ns, name)
    assert v3.version() == QUuid.Md5 and v5.version() == QUuid.Sha1
    assert v3 != v5
    if isinstance(name, str):
        assert v3.toString(QUuid.WithoutBraces) == str(uuid.uuid3(uuid.NAMESPACE_DNS, name))
        assert v5.toString(QUuid.WithoutBraces) == str(uuid.uuid5(uuid.NAMESPACE_DNS, name))
    assert QUuid.createUuidV5(ns, name) == v5


def test_null_and_random_uuid():
    """Invalid UUID data yields a null value and random UUIDs have the v4 layout."""
    assert QUuid("garbage").isNull() and QUuid.fromRfc4122(b"short").isNull()
    value = QUuid.createUuid()
    assert value.version() == QUuid.Random and value.variant() == QUuid.DCE
    assert value != QUuid.createUuid()


@pytest.mark.parametrize("seed", (0, 1, 23, 2**32 - 1, 1281, 2**63))
def test_seed_and_copy(seed):
    """Seeded streams reproduce and a copy preserves the stream position."""
    first, second = QRandomGenerator(seed), QRandomGenerator(seed)
    assert [first.generate() for _ in range(20)] == [second.generate() for _ in range(20)]
    assert 0 <= first.generate64() < 2**64
    clone = QRandomGenerator(first)
    assert first.generateDouble() == clone.generateDouble()
    first.seed(seed)
    assert first.generate() == QRandomGenerator(seed).generate()


@pytest.mark.parametrize("bounds", ((1,), (7,), (-7, -2), (-2, 9), (0.001,), (2.5,), (-10.5, 0.5), (1, 1.001)))
def test_bounded_random(bounds):
    """Generated samples remain inside half-open integer and float bounds."""
    lower, upper = (0, bounds[0]) if len(bounds) == 1 else bounds
    rng = QRandomGenerator(17)
    samples = [rng.bounded(*bounds) for _ in range(32)]
    assert all(lower <= value < upper for value in samples)
    assert isinstance(samples[0], int if isinstance(upper, int) else float)


def test_process_random_generators():
    """Shared generators keep identity and independent secure streams remain usable."""
    assert QRandomGenerator.global_() is getattr(QRandomGenerator, "global")()
    assert QRandomGenerator.system() is QRandomGenerator.system()
    assert 0 <= QRandomGenerator.system().generateDouble() < 1
    assert 0 <= QRandomGenerator.securelySeeded().generate() < 2**32
    with pytest.raises(ValueError):
        QRandomGenerator.global_().seed(1)


@pytest.mark.parametrize("text,segments,suffix", (
    ("", [], 0), ("release", [], 0), ("3", [3], 1), ("1.2.0-alpha", [1, 2, 0], 5),
    ("02.03rc", [2, 3], 5), ("1..2", [1], 1), ("2.3.", [2, 3], 3),
    ("1.2147483648", [1], 1), ("2147483647", [2147483647], 10),
    ("v1.2", [], 0), ("1.2.post3", [1, 2], 3), ("0.0.0", [0, 0, 0], 5),
))
def test_version_parsing(text, segments, suffix):
    """Parse decimal segments up to the first non-version suffix."""
    value, index = QVersionNumber.fromString(text)
    assert value.segments() == segments and index == suffix
    assert value.toString() == ".".join(map(str, segments))
    assert value == QVersionNumber(segments)


def test_version_comparisons():
    """Trailing zeroes affect comparison until explicitly normalized."""
    short, long = QVersionNumber(1, 2), QVersionNumber(1, 2, 0)
    assert short < long and QVersionNumber.compare(short, long) == -1
    assert long.normalized() == short and not long.isNormalized()
    assert long.majorVersion() == 1 and long.minorVersion() == 2 and long.microVersion() == 0
    assert short.isPrefixOf(long)
    assert QVersionNumber.commonPrefix(long, QVersionNumber(1, 2, 3)) == short
    assert QVersionNumber().isNull()


def test_system_and_library_metadata():
    """Machine metadata is sourced from the interpreter and KestrelUI package."""
    assert QSysInfo.WordSize == struct.calcsize("P") * 8
    assert QSysInfo.ByteOrder == (QSysInfo.LittleEndian if sys.byteorder == "little" else QSysInfo.BigEndian)
    assert QSysInfo.machineHostName() == platform.node()
    for getter in (QSysInfo.productType, QSysInfo.productVersion, QSysInfo.prettyProductName,
                   QSysInfo.kernelType, QSysInfo.kernelVersion, QSysInfo.currentCpuArchitecture,
                   QSysInfo.buildCpuArchitecture):
        assert getter()
    version = QLibraryInfo.version()
    assert version == QVersionNumber.fromString(kestrelui.__version__)[0]
    assert core.PYQT_VERSION_STR == kestrelui.__version__
    assert QT_VERSION == (version.majorVersion() << 16) + (version.minorVersion() << 8) + version.microVersion()
    assert core.QElapsedTimer().isMonotonic()


def test_os_versions():
    """OS families compare only within the same system and ignore missing suffixes."""
    window = QOperatingSystemVersion(QOperatingSystemVersion.Windows, 10, 0, 19045)
    minimum = QOperatingSystemVersion(QOperatingSystemVersion.Windows, 10)
    mac = QOperatingSystemVersion(QOperatingSystemVersion.MacOS, 14)
    assert window >= minimum and window <= minimum and not window < minimum
    assert not window >= mac and not window <= mac
    assert window.type() == QOperatingSystemVersion.OSType.Windows
    assert window.majorVersion() == 10 and window.minorVersion() == 0 and window.microVersion() == 19045
    assert minimum.minorVersion() == minimum.microVersion() == -1
    assert QOperatingSystemVersion.current().type() == QOperatingSystemVersion.currentType()
