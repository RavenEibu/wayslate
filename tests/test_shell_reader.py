"""The reader of command lines: how it splits them, and whether the guard names what the shells of this computer really change."""
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tools.wayslate import agent_guard, shell_reader
from tools.wayslate.shell_reader import Operator


def shown(tokens):
    """The tokens in one line: an operator in brackets, and behind a word the commands that run inside it."""
    return " ".join(f"[{token}]".replace("\n", "NL") if isinstance(token, Operator) else
                    (token.replace("\n", "NL") or "''") + "".join(f"{{{shown(run)}}}" for run in token.runs) for token in tokens)


class Split(unittest.TestCase):
    def check(self, *cases, shell="bash"):
        for text, expected in cases:
            self.assertEqual(shown(shell_reader.read(text, shell)), expected, text)

    def test_words_operators_and_quotes(self):
        self.check(
            ("ls -la|wc", "ls -la [|] wc"), ("a&&b||c;d&", "a [&&] b [||] c [;] d [&]"), ("a |\n b", "a [|] [NL] b"),
            ("echo 'a > b' \"c | d\" e\\>f", "echo a > b c | d e>f"), ("echo '' \"\"", "echo '' ''"), ("a'b'\"c\"d", "abcd"),
            ("ls 2>&1 >/dev/null", "ls [>&] 1 [>] /dev/null"), ("rm 2 >f", "rm 2 [>] f"), ("a>|b", "a [>|] b"), ("a &>>b", "a [&>>] b"),
            ("echo a\\\nb \\\n c", "echo ab c"), ('echo "a\\"b" "a\\b"', 'echo a"b a\\b'), ("echo $'it\\'s\\n'", "echo it'sNL"))

    def test_a_comment_starts_only_where_a_word_can(self):
        self.check(("ls # it's > f\nls", "ls [NL] ls"), ("echo a#b 'c' #d", "echo a#b c"), ("echo a\\ #b >f", "echo a #b [>] f"),
                   ("(# it's\nls)", "[(] [NL] ls [)]"), ("echo ${#x} $# >f", "echo ${#x} $# [>] f"), ("ls *(#qN) >f", "ls * [(] #qN [)] [>] f"))

    def test_what_runs_inside_a_word_is_kept_apart(self):
        self.check(
            ('echo "a $(ls "b c") d"', 'echo a $(ls "b c") d{ls b c}'), ("x=$(ls)y", "x=$(ls)y{ls}"), ("echo `ls \\`pwd\\``", "echo `ls \\`pwd\\``{ls `pwd`{pwd}}"),
            ("echo ${x:-$(ls > f)}", "echo ${x:-$(ls > f)}{ls [>] f}"), ("diff <(a) <(b)>c", "diff <(a){a} <(b){b} [>] c"),
            ('"$(case x in a|b) ls;; (c) pwd;; esac)"', "$(case x in a|b) ls;; (c) pwd;; esac){case x in [;] ls [;;] [;] pwd [;;] esac}"),
            ("echo '$(ls)' \\$(ls", "echo $(ls) $ [(] ls"), ("$(ls # it's )\n)", "$(ls # it's )NL){ls [NL]}"))

    def test_a_comparison_is_no_redirection(self):
        self.check(
            ("echo $((1 > 0))>f", "echo $((1 > 0)) [>] f"), (">f [[ a > b ]]", "[>] f [[ a [>] b ]]"), ("A=1 [[ a > b ]]", "A=1 [[ a [>] b ]]"), ("(( $(ls | wc -l) > 9 )) && a", "(( $(ls | wc -l) > 9 )){ls [|] wc -l} [&&] a"),
            ("if [[ a > b && ( c < d ) ]]; then ls; fi", "if [[ a > b && ( c < d ) ]] [;] then ls [;] fi"), ("echo [[ a >b", "echo [[ a [>] b"),
            ("((a; b) > c)", "[(] [(] a [;] b [)] [>] c [)]"), ("for ((i=0; i<3; i++)); do ls; done", "for ((i=0; i<3; i++)) [;] do ls [;] done"))
        self.check(("((a > 5))", "[(] [(] a [>] 5 [)] [)]"), ("[[ a > 5 ]]", "[[ a [>] 5 ]]"), ("echo $((1 > 0))", "echo $((1 > 0))"), ("a &>b", "a [&] [>] b"), shell="dash")

    def test_a_document_takes_the_place_of_its_name(self):
        self.check(
            ("cat <<'E' > f\n$(ls) `it's`\nE\nls", "cat [<<] $(ls) `it's` [>] f [NL] ls"), ("cat <<E\n\"$(ls)\" it's\nE", "cat [<<] \"$(ls)\" it's{ls} [NL]"),
            ("a <<-E; b\n\tx\n\tE\nc", "a [<<-] x [;] b [NL] c"), ("a <<X <<Y\n1\nX\n2\nY\nb", "a [<<] 1 [<<] 2 [NL] b"),
            ("m \"$(cat <<'E'\nit's (odd\nE\n)\"; ls", "m $(cat <<'E'NLit's (oddNLENL){cat [<<] it's (odd [NL]} [;] ls"),
            ("m $(cat <<E\nx\nE)", "m $(cat <<ENLxNLE){cat [<<] x [NL]}"), ("echo '<<E'\nls", "echo <<E [NL] ls"), ("cat <<<'a b'", "cat [<<<] a b"))
        body = shell_reader.read("bash <<E\necho $x $(ls)\nE")[2]
        self.assertEqual((body.document, body.rest), (True, "echo $x "))  # what is left for the shell that gets it

    def test_the_shells_of_windows_have_their_own_signs(self):
        self.check(
            ("Set-Content `\n  -Path a\\b.txt `\n  'it''s'", "Set-Content -Path a\\b.txt it's"), ('echo "a `"b` c" # it\'s\nls', 'echo a "b c [NL] ls'),
            ("if ($x) {rm b} else {ls}", "if [(] $x [)] [;] { rm b [;] } else [;] { ls [;] }"), ("@'\nit's > x\n'@ | sc b", "it's > x [|] sc b"),
            ('x "$(rm b)"', "x $(rm b){rm b}"), ("((a > b))", "[(] [(] a [>] b [)] [)]"), shell="powershell")
        self.check(("del /q it's a^&b & dir", "del /q it's a&b [&] dir"), ('del "a b" # c', "del a b # c"), shell="cmd")

    def test_a_word_knows_whether_the_shell_changes_it(self):
        words = shell_reader.read("""echo '$a' \\$b "$c" $((1)) $(ls) ${d} e 'f'$ "5$" `ls`""")
        self.assertEqual([word.exact for word in words], [True, True, True, False, False, False, False, True, True, True, False])

    def test_a_text_that_no_shell_takes_is_still_read(self):
        for text in ("echo 'a", 'echo "$(ls', "echo `ls", "echo $(ls", "echo ${x", "cat <<E\n$(ls\nE"):
            with self.assertRaises(ValueError, msg=text):
                shell_reader.read(text)
        self.assertEqual(shown(shell_reader.read_loosely("it's $(rm b; `rm c` > d")), "it s $(rm b; NLrm cNL > d{rm b [;] [NL] rm c [NL] [>] d}")
        for text in ("", " ", "\\", "$", "(", ")", "))", ";;", "esac", "]]", "<<", ">", "2>", "${", "}", "&&", "case", "case x in", "'@", "a\\"):
            for shell in ("bash", "dash", "powershell", "cmd"):
                shell_reader.read_loosely(text, shell)

    def test_any_text_comes_to_an_end(self):
        pick, parts = random.Random(5), ["'", '"', "`", "\\", "$(", "$((", "((", "))", ")", "(", "${", "}", "{", "[[", "]]", "<<E", "\nE\n", "\n", " ", ";;", "|",
                                          ">", "<(", "#", "$'", "@'\n", "case ", " in ", "esac", "a", "\U000f0001", "\ue000", "\r\n"]
        for _ in range(400):
            text = "".join(pick.choice(parts) for _ in range(pick.randint(1, 40)))
            for shell in ("bash", "sh", "pwsh", "cmd"):
                try:
                    shell_reader.read(text, shell)
                except ValueError:
                    pass
                shell_reader.read_loosely(text, shell)
        shell_reader.read_loosely("$((" * 60)  # each one is tried as a calculation only once


@unittest.skipIf(os.name == "nt", "it compares with the shells of a Unix system")
class RealShells(unittest.TestCase):
    """Each command runs in every shell that is here. The guard has to ask for a receipt for what changed, and for nothing else."""

    # In `a/`, which holds `old` and `sub/`, next to an empty `b/`.
    ALL = (
        "echo x > f", "echo x>>f", "echo a\\ #b > f", "echo x >f # it's > g", "# don't\ntouch f", "(# don't\ntouch f)", "echo '>g' \"> g\" \\> g",
        "echo $((n+1))>f", "echo $((1+1))2>f", "echo $((3>2)) $(( (1+2) > 2 ))", 'echo "$((1 > 0))"', "echo $( (echo x > f) )", "(echo a; echo b) > f",
        "[ a = b ] || touch f", "sh -c 'echo>f'", "sh -c '>f'", "eval '>f'", "eval touch f", "x='a > g'; echo \"$x\"", "echo ${n:-a}>f",
        'echo "${n:-$(touch f)}"', "echo `touch f`", 'echo "`touch f`"', "echo '`touch g`' \\`touch g", 'cd ../b && echo "$(touch g)"', 'echo "$(cd ../b; touch g)"; touch f',
        "cat <<EOF >/dev/null\n$(touch f) '\nEOF", "cat <<'EOF' >/dev/null\n$(touch g) '\nEOF\ntouch f", "cat <<EOF >/dev/null && cd ../b\n`touch f`\nEOF",
        "sh <<EOF\ntouch f\nEOF", "cat <<EOF | sh\ntouch f\nEOF", "sh -c 'cat > f <<EOF\ntouch g\nEOF\n'", "cat <<-EOF >f\n\ttouch g\n\tEOF",
        "cd ../b; touch g; cd - >/dev/null; touch f", "cd ../b; cd \"$OLDPWD\"; touch f", "(cd ../b); touch f", "cd ../b | cat; touch f", "cd ../b &\nwait\ntouch f",
        "cd() { :; }; cd ../b; touch f", "(exit 1); touch f", "exit | cat; touch f", "false && exit; touch f", "f() { exit; }; touch f", "exit 0; touch f",
        "cd ../b && true &\nwait\ntouch f", "cd ../b\ncd ../a && true &\nwait\ntouch f", "{ cd ../b; echo x; } > f", "cd ../b || exit 1\ntouch g", "cd ../b || { echo no; exit 1; }\ntouch g", "cd ../none 2>/dev/null || touch f",
        "mkdir -p ../b/new && cd ../b/new && touch g", "mkdir -p ../b/new; cd ../b/new\ntouch g", "if [ -d none ]; then cd ../b; fi; touch f", "[ -d none ] && cd ../b; touch f", "{ false && cd ../b; touch f; }",
        "if [ -d sub ]; then cd sub; else touch g; fi 2>/dev/null; cd ..; touch f", "f() { cd ../b; }; touch f", "case x in y) cd ../b;; esac; touch f",
        "case x in\n  (x|y) touch f ;;\nesac", "while read l; do echo \"$l\"; done < old > f", "for i in 1 2; do touch f; cd sub; done", "true |\n  touch f", "false ||\n  touch f", "! touch f",
        "rm old", "mv old f", "cp old f", "cp old sub", "sed -i.b s/x/y/ ../b/none 2>/dev/null; touch f", "ls 2>&1 >&2 | cat", "ls 2>/dev/null >/dev/null",
        "find . \\( -name old -o -name none \\) -print > f", "touch -- '$x'", "touch \"a b\" 'c'", "touch \U000f0001 && echo \"\U000f0001 $(date)\" > f")
    # Not for a plain `sh`.
    FULL = (
        "exit() { :; }; exit; touch f", "function exit { :; }; exit; touch f", "((3 > 2))>f", "if (( $(ls | wc -l) > 0 )); then touch f; fi", "[[ b > a ]] && touch f", "[[ b > a ]]>f", "time [[ b > a ]]", "! [[ b > a ]]", "((echo a; echo b) > f)", "for ((i=0; i<2; i++)); do echo $i; done > f",
        "pushd ../b >/dev/null; touch g; popd >/dev/null; touch f", "pushd ../b >/dev/null && popd >/dev/null && touch f", "bash<<<'>f'", "cat <(echo x) > f", "echo t > >(cat > f); sleep .1",
        "cp <(echo x) f", "echo $'it\\'s > g' > f", "bash -c $'touch f'", 'echo "$(case x in x) touch f;; esac)"', "m=\"$(cat <<'EOF'\nit's (odd) > g\nEOF\n)\"; touch f", "echo x &>f", "time { touch f; }")

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def run_in(self, shell, command, number):
        """Return what the command changed in `a/`, or None when this shell does not take it."""
        place = self.base / f"{shell}{number}"
        for folder in ("a/sub", "b"):
            (place / folder).mkdir(parents=True)
        (place / "a/old").write_text("x\n", encoding="utf-8")
        flags = {"bash": ["--norc"], "zsh": ["-f"]}.get(shell, [])
        env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "LC_ALL": "C.UTF-8"}
        done = subprocess.run([shell, *flags, "-c", command], cwd=place / "a", env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        if re.search("syntax error|parse error|unexpected", done.stderr, re.I):
            return None
        left = {path.relative_to(place / "a").as_posix() for path in (place / "a").rglob("*")}
        return left ^ {"old", "sub"}, place

    def asked(self, shell, command, place):
        needs = []
        with mock.patch.multiple(agent_guard, _REPOS=(agent_guard.Repo(place / "a"),), _NEEDS=needs):
            self.assertIsNone(agent_guard._check_text(command, [place / "a"], [], True, shell), command)
        return {detail for _, operation, detail in needs if operation == "edit"}

    def test_the_guard_names_what_a_shell_changes(self):
        compared = 0
        for shell in filter(shutil.which, ("bash", "zsh", "dash")):
            if shell == "bash" and int(subprocess.run(["bash", "-c", "echo $BASH_VERSINFO"], capture_output=True, text=True).stdout) < 5:
                continue  # version 3 reads a quote in a document inside `$(...)` in its own way
            for number, command in enumerate((*self.ALL, *(self.FULL if shell != "dash" else ()))):
                found = self.run_in(shell, command, number)
                if found is None:
                    continue
                changed, place = found
                if command == "cp old sub":
                    changed = {"sub"}  # the guard names the folder that it goes to
                # A branch that did not run is asked for as well. And zsh sends only the last part of `cd X && Y &` to the
                # background, while the guard does not know which shell a client uses.
                maybe = {"g"} if "else touch g" in command else {"f"} if "true &" in command else set()
                self.assertEqual(self.asked(shell, command, place) - {"sub/g"} | maybe, changed | maybe, (shell, command))
                compared += 1
        if compared:
            self.assertGreater(compared, 60)


if __name__ == "__main__":
    unittest.main()
