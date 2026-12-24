"""The project's public name, its address, that of the page online and the credit line, in one place.

``tools/set_project.py`` changes the name and the addresses here and everywhere else they are written.
"""
import re

NAME = "DMD Colour Map"
LINK = "https://github.com/KingHavok/dmd-colour-map"
PAGE = "https://kinghavok.github.io/dmd-colour-map/"


def credit(name, link):
    """The line for the build notes. The licence has a sentence of its own, so that nobody takes it for that of the whole pack."""
    return "Uses detection masks from %s (%s). The masks are under CC BY 4.0." % (name, link)


CREDIT = credit(NAME, LINK)


def files(link):
    """Where the plain files are, for programs: GitHub has a separate address for that."""
    return re.sub(r"^https://github\.com/", "https://raw.githubusercontent.com/", link) + "/HEAD"


def chosen(value):
    """Whether a name or an address is a real one, not the stand-in in square brackets."""
    return not value.startswith("[")


def notice():
    """What every map says about its licence: maps get copied one by one."""
    return dict(id="CC-BY-4.0", credit=CREDIT, more="You may sell what you make with these masks. Colourisation packs may also be locked and have terms of their own, "
                "if they name the project in their build notes or where people get them. See LICENSING.md in the project.")
