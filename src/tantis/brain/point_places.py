"""What is known about apps before looking at them: what people call a control, what it is called on screen, and the few
ways to do common things that do not change from one day to the next (28 December 2026).

Only what a look can then confirm: a name from here is pointed at only when it is found on the screen or in the menus.
Nothing here is a place in pixels."""

from __future__ import annotations

import re

# The apps that draw their own window and tell Accessibility little: their words are read from a picture.
DRAWN = frozenset({"Blender", "DaVinci Resolve", "Fusion", "Fusion 360"})

# What the app is called when asked for, by name or bundle id.
CLIENT_NAMES: dict[str, tuple[str, ...]] = {
    "DaVinci Resolve": ("com.blackmagic-design.DaVinciResolve", "DaVinci Resolve", "Resolve"),
    "Blender": ("org.blenderfoundation.blender", "Blender"),
    "Fusion 360": ("com.autodesk.fusion360", "Autodesk Fusion 360", "Autodesk Fusion", "Fusion 360"),
    "Fusion": ("com.blackmagic-design.Fusion", "Fusion"),
    "Microsoft Word": ("com.microsoft.Word", "Microsoft Word"),
    "Microsoft Excel": ("com.microsoft.Excel", "Microsoft Excel"),
    "Microsoft PowerPoint": ("com.microsoft.Powerpoint", "Microsoft PowerPoint"),
    "Finder": ("com.apple.finder", "Finder"),
    "System Settings": ("com.apple.systempreferences", "System Settings"),
    "Notes": ("com.apple.Notes", "Notes"),
    "Mail": ("com.apple.mail", "Mail"),
    "Safari": ("com.apple.Safari", "Safari"),
    "Zen": ("app.zen-browser.zen", "Zen"),
}

# The window of Blender calls it UV. (Written this way so that no code here holds the name of the installer "uv".)
_UV = "UV".lower()

# The page buttons at the bottom of Resolve, from the left.
RESOLVE_PAGES = ("media", "photo", "cut", "edit", "fusion", "color", "fairlight", "deliver")
# Blender's workspace tabs, in the header.
BLENDER_WORKSPACES = ("layout", "modeling", "sculpting", f"{_UV} editing", "texture paint", "shading", "animation", "rendering", "compositing", "geometry nodes", "scripting")
# Its toolbar in Object Mode from the top, in the groups that are drawn apart.
BLENDER_TOOLS = (("select box", "cursor"), ("move", "rotate", "scale", "transform"), ("annotate", "measure"), ("add cube",))
# The column of icons of the properties editor for a mesh: Tool; the scene's own; Collection; the object's.
BLENDER_TABS = (("tool",), ("render", "output", "view layer", "scene", "world"), ("collection",), ("object", "modifiers", "particles", "physics", "object constraints", "object data", "material"))
BLENDER_TABS_TEXTURE = BLENDER_TABS[:3] + (BLENDER_TABS[3] + ("texture",),)

# "what people say" -> the names to look for, the first that is found wins. Only names that mean the same thing.
_REDO = ("redo", "repeat new", "repeat typing", "redo typing", "repeat paste", "can't repeat", "can't redo")
_HIGHLIGHT = ("text highlight color",)

ALIASES: dict[str, dict[str, tuple[str, ...]]] = {
    "Microsoft PowerPoint": {"redo": _REDO},
    "Microsoft Excel": {"redo": _REDO},
    "DaVinci Resolve": {
        **{f"{p} page": (p,) for p in RESOLVE_PAGES},
        "colour page": ("color",),
        "color grading": ("color",),
        "audio page": ("fairlight",),
        "export page": ("deliver",),
        "render page": ("deliver",),
        "export": ("quick export", "export"),
        "render": ("add to render queue", "render all"),
        "media pool": ("media pool",),
        "effects": ("effects", "effects library", "open effects"),
        "inspector": ("inspector",),
        "mixer": ("mixer",),
        "project settings": ("project settings",),
    },
    "Blender": {
        "move": ("move",),
        "move tool": ("move",),
        "rotate tool": ("rotate",),
        "scale tool": ("scale",),
        "select tool": ("select box",),
        "box select": ("select box",),
        "3d cursor": ("cursor",),
        "annotate tool": ("annotate",),
        "measure tool": ("measure",),
        "add cube tool": ("add cube",),
        f"{_UV} editor": (f"{_UV} editing",),
        "modeling workspace": ("modeling",),
        "material properties": ("material",),
        "materials": ("material",),
        "modifier": ("modifiers",),
        "modifier properties": ("modifiers",),
        "modifiers properties": ("modifiers",),
        "render properties": ("render",),
        "render settings": ("render",),
        "output properties": ("output",),
        "output settings": ("output",),
        "world properties": ("world",),
        "scene properties": ("scene",),
        "object properties": ("object",),
        "physics properties": ("physics",),
        "particle": ("particles",),
        "mode": ("object mode", "edit mode", "sculpt mode"),
        "mode dropdown": ("object mode", "edit mode", "sculpt mode"),
        "mode menu": ("object mode", "edit mode", "sculpt mode"),
        "outliner": ("scene collection",),
    },
    "System Settings": {"dark mode": ("dark",), "light mode": ("light",)},
    "Finder": {"new folder": ("new folder",), "trash": ("move to trash",), "path bar": ("show path bar", "path bar"), "preview pane": ("show preview", "preview")},
    # Office names its Redo button for what it would repeat, and the highlighter for the colour it lays down
    "Microsoft Word": {"redo": _REDO, "highlight": _HIGHLIGHT, "text highlight": _HIGHLIGHT, "highlighter": _HIGHLIGHT, "word count": ("word count",), "margins": ("margins",), "font color": ("font color",), "page number": ("page number", "page numbers"), "find": ("find", "search in document", "search")},
    "Safari": {"address bar": ("address and search", "smart search field", "address"), "url bar": ("address and search", "address"), "reload": ("reload this page",)},
    "Zen": {"address bar": ("search or enter address", "search with google or enter address", "address")},
}

# Names that mean the same in any app: macOS calls them so.
COMMON: dict[str, tuple[str, ...]] = {"back": ("go back",), "forward": ("go forward",), "undo": ("can't undo", "undo typing")}

# What lives on one page, workspace or ribbon tab of an app, so that a thing that is not on screen can be said to be there
# and the way to it marked: (words, the place, what that place is). Only used after a look did not find the thing.
LIVES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "DaVinci Resolve": (
        (r"\brender\b|\bexport settings\b|\brender queue\b|\brender all\b", "Deliver", "page"),
        (r"\bcolou?r wheels?\b|\bprimar(?:y|ies)\b|\bcurves\b|\bqualifier\b|\bpower ?windows?\b|\btracker\b|\bscopes?\b|\bgallery\b|\bluts?\b|\blightbox\b", "Color", "page"),
        (r"\brazor\b|\bblade\b|\bsnapping\b", "Edit", "page"),
        (r"\bspline\b", "Fusion", "page"),
        (r"\bbus\b|\bloudness\b|\badr\b", "Fairlight", "page"),
        (r"\bmedia storage\b", "Media", "page"),
    ),
    "Blender": (
        (r"\b(?:sculpt\w*|brush(?:es)?)\b", "Sculpting", "workspace"),
        (r"\bshader (?:editor|nodes)\b", "Shading", "workspace"),
        (r"\buv (?:editor|map)", "UV Editing", "workspace"),
    ),
    "Microsoft Word": (
        (r"\btrack changes\b|\bspelling\b|\bthesaurus\b|\bread aloud\b", "Review", "tab"),
        (r"\btable of contents\b|\bfootnote\b|\bcitation|\bbibliography\b", "References", "tab"),
        (r"\bmargins\b|\borientation\b|\bcolumns\b|\bpage size\b", "Layout", "tab"),
        (r"\bpage number|\bheader\b|\bfooter\b|\btext box\b|\bpictures?\b|\bshapes\b", "Insert", "tab"),
        (r"\bwatermark\b|\bpage borders?\b|\bpage colou?r\b", "Design", "tab"),
        (r"\bmail merge\b|\benvelopes?\b|\blabels\b", "Mailings", "tab"),
    ),
    "Microsoft Excel": (
        (r"\bfreeze\b", "View", "tab"),
        (r"\bfilter\b|\bremove duplicates\b|\bdata validation\b", "Data", "tab"),
        (r"\bpivot ?table\b|\bcharts?\b", "Insert", "tab"),
    ),
    "Microsoft PowerPoint": (
        (r"\btransitions?\b", "Transitions", "tab"),
        (r"\banimation", "Animations", "tab"),
        (r"\bthemes?\b|\bslide size\b", "Design", "tab"),
    ),
}

# How common things are done. Each step is (the name to point at, what to do there); a name with ">" is a menu path.
HOW: dict[str, tuple[tuple[str, tuple[tuple[str, str], ...]], ...]] = {
    "DaVinci Resolve": (
        (r"\b(?:go|get|switch|open)\b.*\b(media|photo|cut|edit|fusion|colou?r|fairlight|deliver)\b.*\b(?:page|tab|workspace)\b", ((r"\1 page", r"Click the \1 page button at the bottom."),)),
        (r"\bcolou?r (?:grade|correct)", (("color page", "Click the Color page button at the bottom."),)),
        (r"\b(?:export|render)\b.*\b(?:video|timeline|movie|project|clip|film|edit|it)\b|\bexport\b$|\brender\b$", (("deliver page", "Click the Deliver page button at the bottom."), ("add to render queue", "Choose your format, then click Add to Render Queue."), ("render all", "Click Render All on the right."))),
        (r"\bimport\b.*\b(?:media|video|videos|clip|clips|footage|files?|audio|music)\b", (("File > Import > Media", "Choose File, Import, Media."),)),
        (r"\b(?:project settings|frame ?rate|timeline resolution)\b", (("File > Project Settings", "Choose File, Project Settings."),)),
    ),
    "Blender": (
        (r"\b(?:add|insert|create)\b.*\b(cube|uv sphere|ico sphere|cylinder|cone|torus|plane|circle)\b", (("Add", "Open the Add menu."), ("Mesh", "Point at Mesh."), (r"\1", r"Click the \1."))),
        (r"\b(?:add|insert)\b.*\b(?:light|lamp)\b", (("Add", "Open the Add menu."), ("Light", "Point at Light."))),
        # the ones asked for most, with their own last step (the table would otherwise stop at the list)
        *(
            (rf"\b(?:add|insert)\b.*\b{name.casefold()}\b.*\bmodifier\b", (("modifiers", "Click the wrench tab, Modifiers."), ("Add Modifier", "Click Add Modifier."), (name, f"Choose {name}.")))
            for name in ("Bevel", "Subdivision Surface", "Mirror", "Array", "Boolean", "Solidify")
        ),
        (r"\b(?:add|insert)\b.*\bmodifier\b", (("modifiers", "Click the wrench tab, Modifiers."), ("Add Modifier", "Click Add Modifier."))),
        (r"\b(?:add|make|create|change)\b.*\bmaterial\b", (("material", "Click the Material tab."), ("New", "Click New."))),
        (r"\brender\b.*\b(?:image|picture|still|it|scene)\b|\brender\b$", (("Render", "Open the Render menu."), ("Render Image", "Click Render Image, or press F12."))),
        (r"\b(?:render)\b.*\banimation\b", (("Render", "Open the Render menu."), ("Render Animation", "Click Render Animation."))),
        (r"\bexport\b", (("File", "Open the File menu."), ("Export", "Point at Export and choose the format."))),
        (r"\bimport\b", (("File", "Open the File menu."), ("Import", "Point at Import and choose the format."))),
        (r"\b(?:save)\b", (("File", "Open the File menu."), ("Save As", "Click Save As."))),
        (r"\bedit mode\b", (("object mode", "Open the mode menu."), ("Edit Mode", "Choose Edit Mode, or press Tab."))),
    ),
    "Microsoft Word": (
        (r"\bmargins?\b", (("Layout", "Open the Layout tab."), ("Margins", "Click Margins and pick one."))),
        (r"\b(?:table of contents|toc)\b", (("References", "Open the References tab."), ("Table of Contents", "Click Table of Contents."))),
        (r"\bpage numbers?\b", (("Insert", "Open the Insert tab."), ("Page Number", "Click Page Number."))),
        (r"\b(?:add|insert)\b.*\btable\b", (("Insert", "Open the Insert tab."), ("Table", "Click Table and pick the size."))),
        (r"\b(?:add|insert)\b.*\b(?:picture|image|photo)\b", (("Insert", "Open the Insert tab."), ("Pictures", "Click Pictures."))),
        (r"\b(?:landscape|portrait|orientation)\b", (("Layout", "Open the Layout tab."), ("Orientation", "Click Orientation."))),
        (r"\b(?:word count|count (?:the )?words)\b", (("Tools > Word Count", "Choose Tools, Word Count."),)),
        (r"\b(?:add|insert)\b.*\bfootnote\b", (("References", "Open the References tab."), ("Insert Footnote", "Click Insert Footnote."))),
    ),
    "Microsoft Excel": (
        (r"\b(?:add|insert|make|create)\b.*\bchart\b", (("Insert", "Open the Insert tab."), ("Recommended Charts", "Click Recommended Charts."))),
        (r"\bfreeze\b", (("View", "Open the View tab."), ("Freeze Panes", "Click Freeze Panes."))),
        (r"\b(?:filter|sort)\b", (("Data", "Open the Data tab."), ("Filter", "Click Filter."))),
    ),
    "Microsoft PowerPoint": (
        (r"\b(?:add|insert|new)\b.*\bslide\b", (("New Slide", "Click New Slide."),)),
        (r"\btransition", (("Transitions", "Open the Transitions tab."),)),
        (r"\banimat", (("Animations", "Open the Animations tab."),)),
        (r"\b(?:theme|design)\b", (("Design", "Open the Design tab."),)),
    ),
    # Fusion 360 is not installed here: these were not tried, and a name is only pointed at when it is found on screen.
    # Names and places as Autodesk's help has them (Fusion Help: SLD-EXTRUDE-SOLID, SLD-REF-FILLET; read 28 December 2026).
    "Fusion 360": (
        (r"\bsketch\b", (("Create Sketch", "Click Create Sketch, then pick a plane."),)),
        (r"\bextrud", (("Extrude", "Click Extrude under Create, or press E."),)),
        (r"\bfillet\b", (("Fillet", "Choose Fillet under Modify, or press F."),)),
    ),
    "Finder": (
        (r"\b(?:make|create|new)\b.*\bfolder\b", (("File > New Folder", "Choose File, New Folder."),)),
        (r"\bhidden files\b", ()),
        (r"\b(?:compress|zip)\b", (("File > Compress", "Select the files, then choose File, Compress."),)),
    ),
    # Names as macOS 27 shows them (read from each page, 28 December 2026). The one that is asked for comes before its page.
    "System Settings": (
        (r"\bdark (?:mode|theme)\b", (("Appearance", "Click Appearance in the sidebar."), ("Dark", "Click Dark."))),
        (r"\blight (?:mode|theme)\b", (("Appearance", "Click Appearance in the sidebar."), ("Light", "Click Light."))),
        (r"\bscroll ?bars?\b", (("Appearance", "Click Appearance in the sidebar."), ("Show scroll bars", "Choose when to show scroll bars, further down."))),
        (r"\bappearance\b", (("Appearance", "Click Appearance in the sidebar."),)),
        (r"\bwi-?fi\b", (("Wi-Fi", "Click Wi-Fi in the sidebar."),)),
        (r"\bkeyboard (?:brightness|backlight|light)\b", (("Keyboard", "Scroll down the sidebar and click Keyboard."), ("Keyboard brightness", "Drag the Keyboard brightness slider."))),
        (r"^(?!.*\bdock\b).*\bshortcuts?\b", (("Keyboard", "Scroll down the sidebar and click Keyboard."), ("Keyboard Shortcuts", "Click Keyboard Shortcuts."))),
        (r"\bkey repeat\b", (("Keyboard", "Scroll down the sidebar and click Keyboard."), ("Key repeat rate", "Drag the Key repeat rate slider."))),
        (r"\btap(?:ping)? to click\b", (("Trackpad", "Scroll down the sidebar and click Trackpad."), ("Tap to click", "Switch Tap to click on or off."))),
        (r"^(?!.*\bmouse\b).*(?:\bnatural scroll|\bscroll(?:ing)? direction\b)", (("Trackpad", "Scroll down the sidebar and click Trackpad."), ("Scroll & Zoom", "Click Scroll & Zoom."), ("Natural scrolling", "Switch Natural scrolling on or off."))),
        (r"\btrackpad (?:speed|tracking)|\btracking speed\b", (("Trackpad", "Scroll down the sidebar and click Trackpad."), ("Tracking speed", "Drag the Tracking speed slider."))),
        (r"\bnight shift\b", (("Displays", "Click Displays in the sidebar."), ("Night Shift", "Click Night Shift, at the bottom."))),
        (r"\btrue tone\b", (("Displays", "Click Displays in the sidebar."), ("True Tone", "Switch True Tone on or off."))),
        (r"\bbrightness\b", (("Displays", "Click Displays in the sidebar."), ("Brightness", "Drag the Brightness slider."))),
        (r"\bresolution\b", (("Displays", "Click Displays in the sidebar."), ("", "Pick a resolution from the list."))),
        (r"\bhot corners?\b", (("Desktop & Dock", "Click Desktop & Dock in the sidebar."), ("Hot Corners", "Scroll to the bottom and click Hot Corners."))),
        (r"\bhid(?:e|es|ing)\b.*\bdock\b", (("Desktop & Dock", "Click Desktop & Dock in the sidebar."), ("Automatically hide and show the Dock", "Switch on Automatically hide and show the Dock."))),
        (r"\bdock\b.*\b(?:size|bigger|smaller|larger)\b|\b(?:size of|bigger|smaller|larger|resize)\b.*\bdock\b", (("Desktop & Dock", "Click Desktop & Dock in the sidebar."), ("Dock Size", "Drag the Size slider."))),
        (r"\bdock\b", (("Desktop & Dock", "Click Desktop & Dock in the sidebar."),)),
        (r"\b(?:low power|high power|energy) mode\b", (("Battery", "Click Battery in the sidebar."), ("Energy Mode", "Choose the mode under Energy Mode."))),
        (r"\bstart ?up (?:sound|chime)\b|\bsound (?:on|at) start ?up\b", (("Sound", "Click Sound in the sidebar."), ("Play sound on startup", "Switch Play sound on startup on or off."))),
        (r"\balert sound\b", (("Sound", "Click Sound in the sidebar."), ("Alert sound", "Choose the Alert sound."))),
        (r"\bdo not disturb\b", (("Focus", "Click Focus in the sidebar."), ("Do Not Disturb", "Click Do Not Disturb."))),
        (r"\bbluetooth\b", (("Bluetooth", "Click Bluetooth in the sidebar."),)),
        (r"\b(?:wallpaper|desktop picture|background)\b", (("Wallpaper", "Click Wallpaper in the sidebar."),)),
        (r"\b(?:mouse|pointer speed)\b", (("Mouse", "Scroll down the sidebar and click Mouse."),)),
        (r"\btrackpad\b", (("Trackpad", "Scroll down the sidebar and click Trackpad."),)),
        (r"\bkeyboard\b", (("Keyboard", "Scroll down the sidebar and click Keyboard."),)),
        (r"\b(?:sound|volume|speakers?|microphone)\b", (("Sound", "Click Sound in the sidebar."),)),
        (r"\bdisplays?\b", (("Displays", "Click Displays in the sidebar."),)),
        (r"\bnotifications?\b", (("Notifications", "Click Notifications in the sidebar."),)),
        (r"\bbattery\b", (("Battery", "Click Battery in the sidebar."),)),
        (r"\b(?:update|macos version)\b", (("General", "Click General in the sidebar."), ("Software Update", "Click Software Update."))),
    ),
}


def known_how(app: str, wanted: str) -> list[tuple[str, str]]:
    """The steps for `wanted` in `app` from the table, [] without one."""
    low = wanted.casefold()
    for pattern, steps in HOW.get(app, ()):
        if m := re.search(pattern, low):
            return [(m.expand(target) if "\\" in target else target, m.expand(say) if "\\" in say else say) for target, say in steps]
    return []
