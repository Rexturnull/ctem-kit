"""Small bash-subset parser that yields every simple command, including nested ones.

It is deliberately strict: anything it cannot model (control-flow keywords, functions, unbalanced
quotes, ...) raises ParseError so the caller can deny the command instead of guessing.
"""
import re


class ParseError(Exception):
    pass


class Word(object):
    __slots__ = ("text", "dynamic", "glob")

    def __init__(self, text="", dynamic=False, glob=False):
        self.text = text
        self.dynamic = dynamic
        self.glob = glob

    def __repr__(self):
        return "Word(%r%s%s)" % (self.text, ",dyn" if self.dynamic else "", ",glob" if self.glob else "")


class Redirect(object):
    def __init__(self, op, target):
        self.op = op
        self.target = target  # Word or None


class Simple(object):
    def __init__(self):
        self.argv = []
        self.assigns = []  # [(name, Word)]
        self.redirects = []
        self.sep_before = None  # None, ';', '&&', '||', '|', '|&', '&', '\n'
        self.piped_in = False
        self.nested = 0  # >0 when inside $(), backticks, <() or ( )
        self.heredoc_bodies = []

    @property
    def name(self):
        return self.argv[0].text if self.argv else None

    def __repr__(self):
        return "Simple(%r, redirects=%r)" % ([w.text for w in self.argv], [(r.op, r.target) for r in self.redirects])


RESERVED = {"if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac",
            "function", "select", "{", "}", "[[", "coproc"}
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
MAX_DEPTH = 6
MAX_LEN = 20000

_REDIR_OPS = ("<<<", "<<-", "<<", ">>", ">&", "<&", "&>>", "&>", ">|", ">", "<")


class _Parser(object):
    def __init__(self, text, nested=0, depth=0, out=None):
        if depth > MAX_DEPTH:
            raise ParseError("nesting too deep")
        self.s = text
        self.i = 0
        self.n = len(text)
        self.nested = nested
        self.depth = depth
        self.out = out if out is not None else []
        self.pending_heredocs = []

    # ---- helpers -------------------------------------------------------
    def peek(self, k=0):
        j = self.i + k
        return self.s[j] if j < self.n else ""

    def startswith(self, tok):
        return self.s.startswith(tok, self.i)

    def skip_blanks(self):
        while self.i < self.n:
            c = self.s[self.i]
            if c in " \t":
                self.i += 1
            elif c == "\\" and self.peek(1) == "\n":
                self.i += 2
            elif c == "\r":
                self.i += 1
            else:
                break

    # ---- command list --------------------------------------------------
    def parse_sequence(self, end_char=None):
        sep = None
        piped = False
        while True:
            cmd = Simple()
            cmd.nested = self.nested
            cmd.sep_before = sep
            cmd.piped_in = piped
            term = self.parse_command(cmd, end_char)
            if cmd.argv or cmd.assigns or cmd.redirects:
                self.out.append(cmd)
            piped = term in ("|", "|&")
            sep = term
            if term in ("EOF", ")"):
                if term == ")" and end_char != ")":
                    raise ParseError("unexpected ')'")
                if term == "EOF" and end_char is not None:
                    raise ParseError("unterminated '('")
                return
            if term in ("|", "|&", "&&", "||") and not self._more_follows():
                raise ParseError("dangling operator " + term)

    def _more_follows(self):
        j = self.i
        while j < self.n and self.s[j] in " \t\n":
            j += 1
        return j < self.n

    def parse_command(self, cmd, end_char):
        """Parse one simple command; return the terminator token."""
        while True:
            self.skip_blanks()
            if self.i >= self.n:
                return "EOF"
            c = self.s[self.i]
            if c == "#" and self._at_word_start():
                while self.i < self.n and self.s[self.i] != "\n":
                    self.i += 1
                continue
            if c == "\n":
                self.i += 1
                self._read_heredoc_bodies()
                if cmd.argv or cmd.assigns or cmd.redirects:
                    return "\n"
                continue
            if self.startswith("&&"):
                self.i += 2
                return "&&"
            if self.startswith("||"):
                self.i += 2
                return "||"
            if self.startswith("|&"):
                self.i += 2
                return "|&"
            if c == "|":
                self.i += 1
                return "|"
            if c == ";":
                if self.peek(1) == ";":
                    raise ParseError("';;' outside case")
                self.i += 1
                return ";"
            if c == "&" and self.peek(1) not in (">",):
                self.i += 1
                return "&"
            if c == ")":
                self.i += 1
                return ")"
            if c == "(":
                if cmd.argv or cmd.assigns:
                    raise ParseError("function definition or unexpected '('")
                self.i += 1
                sub = _Parser(self.s, self.nested + 1, self.depth + 1, self.out)
                sub.i = self.i
                sub.pending_heredocs = self.pending_heredocs
                sub.parse_sequence(")")
                self.i = sub.i
                continue
            op = self._match_redirect()
            if op:
                self._read_redirect(cmd, op, fd_prefixed=False)
                continue
            word = self.read_word(cmd)
            if word is None:
                continue
            # numeric fd prefix such as 2> or 1>>
            if word.text.isdigit() and not word.dynamic and self.i < self.n and self.s[self.i] in "<>":
                op = self._match_redirect()
                if op:
                    self._read_redirect(cmd, op, fd_prefixed=True)
                    continue
            if not cmd.argv and ASSIGN_RE.match(word.text) and not word.text.startswith("="):
                name, _, val = word.text.partition("=")
                cmd.assigns.append((name, Word(val, word.dynamic, word.glob)))
                continue
            if not cmd.argv and word.text in RESERVED and not word.dynamic:
                raise ParseError("unsupported shell construct: " + word.text)
            cmd.argv.append(word)

    def _at_word_start(self):
        return self.i == 0 or self.s[self.i - 1] in " \t\n;&|()"

    def _match_redirect(self):
        for op in _REDIR_OPS:
            if self.startswith(op):
                if op in ("<", ">") and self.peek(1) == "(":
                    return None  # process substitution handled in read_word
                return op
        return None

    def _read_redirect(self, cmd, op, fd_prefixed):
        self.i += len(op)
        self.skip_blanks()
        if op in ("<<", "<<-"):
            raw_start = self.i
            w = self.read_word(cmd)
            if w is None or not w.text:
                raise ParseError("missing heredoc delimiter")
            quoted = any(ch in self.s[raw_start:self.i] for ch in "'\"\\")
            self.pending_heredocs.append((w.text, op == "<<-", quoted, cmd))
            cmd.redirects.append(Redirect(op, w))
            return
        if self.i >= self.n or self.s[self.i] in "\n;&|)":
            raise ParseError("redirect without target")
        w = self.read_word(cmd)
        cmd.redirects.append(Redirect(op, w))

    def _read_heredoc_bodies(self):
        while self.pending_heredocs:
            delim, strip_tabs, quoted, owner = self.pending_heredocs.pop(0)
            lines = []
            while True:
                if self.i >= self.n:
                    raise ParseError("unterminated heredoc")
                j = self.s.find("\n", self.i)
                line = self.s[self.i:] if j < 0 else self.s[self.i:j]
                self.i = self.n if j < 0 else j + 1
                cmp_line = line.lstrip("\t") if strip_tabs else line
                if cmp_line == delim:
                    break
                lines.append(line)
            body = "\n".join(lines)
            owner.heredoc_bodies.append(body)
            if not quoted:
                self._scan_expansions(body, owner)

    def _scan_expansions(self, text, owner):
        """Parse $(...) and backticks inside an unquoted heredoc body."""
        i = 0
        while i < len(text):
            if text.startswith("\\", i):
                i += 2
                continue
            if text.startswith("$(", i) and not text.startswith("$((", i):
                sub = _Parser(text, self.nested + 1, self.depth + 1, self.out)
                sub.i = i + 2
                sub.parse_sequence(")")
                i = sub.i
                continue
            if text[i] == "`":
                j = i + 1
                while j < len(text) and text[j] != "`":
                    j += 2 if text[j] == "\\" else 1
                if j >= len(text):
                    raise ParseError("unterminated backtick in heredoc")
                _Parser(text[i + 1:j], self.nested + 1, self.depth + 1, self.out).parse_sequence()
                i = j + 1
                continue
            i += 1

    # ---- words ---------------------------------------------------------
    def read_word(self, cmd):
        buf = []
        dynamic = False
        glob = False
        brace = False
        started = False
        while self.i < self.n:
            c = self.s[self.i]
            if c in " \t\n;&|()":
                break
            if c in "<>":
                if self.peek(1) == "(":
                    self._process_subst()
                    buf.append("<(...)")
                    dynamic = True
                    started = True
                    continue
                break
            started = True
            if c == "\\":
                if self.peek(1) == "\n":
                    self.i += 2
                    continue
                buf.append(self.peek(1))
                self.i += 2
            elif c == "'":
                j = self.s.find("'", self.i + 1)
                if j < 0:
                    raise ParseError("unterminated single quote")
                buf.append(self.s[self.i + 1:j])
                self.i = j + 1
            elif c == '"':
                d = self._double_quoted(buf)
                dynamic = dynamic or d
            elif c == "$":
                d = self._dollar(buf)
                dynamic = dynamic or d
            elif c == "`":
                self._backtick()
                buf.append("`...`")
                dynamic = True
            else:
                if c in "*?[":
                    glob = True
                if c == "{":
                    brace = True
                buf.append(c)
                self.i += 1
        if not started:
            return None
        text = "".join(buf)
        if brace and ("," in text or ".." in text):
            dynamic = True
        return Word(text, dynamic, glob)

    def _double_quoted(self, buf):
        self.i += 1
        dynamic = False
        while True:
            if self.i >= self.n:
                raise ParseError("unterminated double quote")
            c = self.s[self.i]
            if c == '"':
                self.i += 1
                return dynamic
            if c == "\\":
                nxt = self.peek(1)
                if nxt in ('$', '`', '"', "\\"):
                    buf.append(nxt)
                elif nxt == "\n":
                    pass
                else:
                    buf.append("\\" + nxt)
                self.i += 2
            elif c == "$":
                dynamic = self._dollar(buf) or dynamic
            elif c == "`":
                self._backtick()
                buf.append("`...`")
                dynamic = True
            else:
                buf.append(c)
                self.i += 1

    def _dollar(self, buf):
        nxt = self.peek(1)
        if nxt == "(":
            if self.peek(2) == "(":
                self._skip_balanced("(", ")", self.i + 1)
                buf.append("$((...))")
                return True
            self.i += 2
            sub = _Parser(self.s, self.nested + 1, self.depth + 1, self.out)
            sub.i = self.i
            sub.parse_sequence(")")
            self.i = sub.i
            buf.append("$(...)")
            return True
        if nxt == "{":
            start = self.i
            self._skip_balanced("{", "}", self.i + 1)
            buf.append(self.s[start:self.i])
            return True
        if nxt == "'":
            j = self.i + 2
            while j < self.n and self.s[j] != "'":
                j += 2 if self.s[j] == "\\" else 1
            if j >= self.n:
                raise ParseError("unterminated $'...'")
            buf.append(self.s[self.i + 2:j])
            self.i = j + 1
            return True
        if nxt == '"':
            self.i += 1
            return self._double_quoted(buf)
        if nxt and (nxt.isalnum() or nxt in "_@*#?!$-"):
            j = self.i + 1
            if nxt.isalpha() or nxt == "_":
                while j < self.n and (self.s[j].isalnum() or self.s[j] == "_"):
                    j += 1
            else:
                j += 1
            buf.append(self.s[self.i:j])
            self.i = j
            return True
        buf.append("$")
        self.i += 1
        return False

    def _skip_balanced(self, open_c, close_c, pos):
        depth = 0
        j = pos
        while j < self.n:
            c = self.s[j]
            if c == "\\":
                j += 2
                continue
            if c == open_c:
                depth += 1
            elif c == close_c:
                depth -= 1
                if depth == 0:
                    self.i = j + 1
                    return
            j += 1
        raise ParseError("unbalanced " + open_c)

    def _backtick(self):
        j = self.i + 1
        chars = []
        while j < self.n and self.s[j] != "`":
            if self.s[j] == "\\" and j + 1 < self.n:
                chars.append(self.s[j + 1])
                j += 2
            else:
                chars.append(self.s[j])
                j += 1
        if j >= self.n:
            raise ParseError("unterminated backtick")
        _Parser("".join(chars), self.nested + 1, self.depth + 1, self.out).parse_sequence()
        self.i = j + 1

    def _process_subst(self):
        self.i += 2
        sub = _Parser(self.s, self.nested + 1, self.depth + 1, self.out)
        sub.i = self.i
        sub.parse_sequence(")")
        self.i = sub.i


def parse(text, depth=0):
    """Return the list of Simple commands (outer commands appended after their nested ones)."""
    if len(text) > MAX_LEN:
        raise ParseError("command too long")
    if "\x00" in text:
        raise ParseError("NUL byte")
    p = _Parser(text, 0, depth)
    p.parse_sequence()
    if p.pending_heredocs:
        raise ParseError("unterminated heredoc")
    return p.out
