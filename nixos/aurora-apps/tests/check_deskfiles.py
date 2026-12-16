"""Desktop icons: where they sit, and that file work never overwrites."""
import tempfile
from pathlib import Path

from aurora import deskfiles

# New files fill from the top right downwards; saved ones keep their place.
assert deskfiles.arrange(["a", "b", "c"], {}, 4, 2, True) == {"a": (0, 0), "b": (0, 1), "c": (1, 0)}
assert deskfiles.arrange(["new", "kept"], {"kept": (0, 0)}, 4, 3, True) == {"kept": (0, 0), "new": (0, 1)}
# Snapping takes the nearest free square; two never share one.
assert deskfiles.arrange(["a", "b"], {"a": (1.2, 0.9), "b": (0.8, 1.1)}, 4, 4, True)["a"] == (1, 1)
assert len(set(deskfiles.arrange(["a", "b"], {"a": (1, 1), "b": (1, 1)}, 4, 4, True).values())) == 2
# Without snapping they stay where dropped, but never off the screen.
assert deskfiles.arrange(["a", "b"], {"a": (1.3, 0.2), "b": (99, -4)}, 4, 4, False) == {"a": (1.3, 0.2), "b": (3, 0)}

with tempfile.TemporaryDirectory() as tmp:
    desk, other = Path(tmp, "Desktop"), Path(tmp, "Other")
    desk.mkdir(), other.mkdir()
    (desk / "notes.txt").write_text("mine")
    (other / "notes.txt").write_text("theirs")
    assert deskfiles.unique_name(desk, "notes.txt") == "notes 2.txt"
    assert deskfiles.unique_name(desk, "notes.txt", copy=True) == "notes copy.txt"
    assert deskfiles.split_name("a.tar.gz") == ("a", ".tar.gz")
    assert deskfiles.split_name(".bashrc") == (".bashrc", "")
    assert deskfiles.split_name("v1.2", is_dir=True) == ("v1.2", "")

    # A file arriving with a taken name keeps both.
    made, errors = deskfiles.transfer([other / "notes.txt"], desk, move=True)
    assert (made, errors) == ([desk / "notes 2.txt"], [])
    assert (desk / "notes.txt").read_text() == "mine" and (desk / "notes 2.txt").read_text() == "theirs"
    # Moving where it already is does nothing; copying there duplicates.
    assert deskfiles.transfer([desk / "notes.txt"], desk, move=True) == ([desk / "notes.txt"], [])
    assert deskfiles.transfer([desk / "notes.txt"], desk, move=False)[0] == [desk / "notes copy.txt"]
    # A folder can't go inside itself.
    (desk / "stuff" / "inner").mkdir(parents=True)
    made, errors = deskfiles.transfer([desk / "stuff"], desk / "stuff" / "inner", move=True)
    assert made == [] and errors and (desk / "stuff" / "inner").is_dir()
