"""Which keys do something on a Mac: "how do I search in this page", "what's the shortcut for bold" (29 December 2026).

A table and rules, no model: the small one said Command K for finding a word on a page, "asterisks" for bold and "there is no
search function". Only a question is read, never an order ("copy that", "press the copy button"), and every word of it has to be
known, so "how do I copy a DVD" and "how do I save money" go on as before.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Keys:
    name: str
    said: str  # the answer
    asked: str  # what has to be in the question
    everywhere: bool = False  # the Mac's own, or the same in every program
    never: str = ""  # with one of these it is another question
    more: str = ""  # words that only this one knows


_TAB = r"(?:web\s+|browser\s+)?tabs?"
_PAGE = r"(?:web\s*)?(?:page|site)|website|browser"
_PART = r"(?:parts?|areas?|segment|snippet|section|portion|region|piece|bit|corner|selection|selected|crop(?:ped)?|snippet|custom)"
_SNAP = r"(?:screen\s*-?(?:shots?|shotting|caps?|captures?|grabs?|snips?)|captur(?:e|ing)|snap(?:shots?|ping)?|snip(?:ping)?|grab(?:bing)?|shots?)"
_MAC = r"(?:mac(?:book)?|computer|laptop)"
_GO = r"(?:switch|swap|cycle?|mov|chang|go|flip|toggl|jump|swip|navigat|alternat|tab|bounc|rotat)(?:e|p?ing|ing)?"
_OPEN = r"(?:open|creat|mak|start|get|add|launch|pull|bring)(?:e|t?ing)?"

# The first that fits is taken, so the special ones stand before the plain ones.
_TABLE = (
    Keys("paste_plain", "Press Option Shift Command V. In Chrome, Firefox and Google Docs it is Shift Command V.", r"\bpast(?:e|ing)\b.*\b(?:without|no|plain|match(?:ing|es)?|unformatted|only|just\s+(?:the\s+)?text)\b|\bplain\s+(?:text\s+)?past(?:e|ing)\b", True, more="but without no plain match matching matches unformatted only format formatting formatted style styles styling color colors colour colours font fonts weird extra original source destination losing keeping"),
    Keys("copy_file", "Select it in Finder and press Command C. Then open the other folder and press Command V.", r"\bcopy(?:ing)?\b.*\b(?:files?|folders?)\b", more="from one folder folders another place location different elsewhere paste into"),
    Keys("copy_paste", "Press Command C to copy, then Command V to paste.", r"\bcopy(?:ing)?\b.*\bpast(?:e|ing)\b", True, more="somewhere else elsewhere", never=r"\bfrom\b"),
    Keys("cut_paste", "Press Command X to cut, then Command V to paste.", r"\bcut(?:ting)?\b.*\bpast(?:e|ing)\b", True, more="somewhere else elsewhere move"),
    Keys("shot_copy", "Press Control Shift Command 4 and drag over the part you want. It is copied and no file is made.", rf"\b{_SNAP}\b.*\bclipboard\b|\bcopy(?:ing)?\b.*\bscreen\s*-?shots?\b", True, more="clipboard straight directly save saving put saved copied file instead", never=r"\bpaste"),
    Keys("shot_window", "Press Shift Command 4, then Space, and click the window.", rf"\b{_SNAP}\b.*\bwindows?\b|\bwindow\s+{_SNAP}\b", True, more="as photo not entire full screen desktop instead only shadow", never=rf"\b{_PART}\b|\bfull\s*-?screen\s+(?:window|mode)"),
    Keys("shot_part", "Press Shift Command 4 and drag over the part you want.", rf"\b{_SNAP}\b.*\b{_PART}\b|\b{_PART}\b.*\b{_SNAP}\b|\btak(?:e|ing)\s+a\s+shot\b.*\b(?:part|area|section|portion)\b|\bpartial\b.*\b{_SNAP}\b", True, more="little tiny photo select selecting selected not entire full whole instead only small certain partial drag dragging portions areas"),
    Keys("film", "Press Shift Command 5, then choose what to record.", r"\bscreen\s*-?record(?:ings?|er)?\b|\b(?:record(?:ing)?|film(?:ing)?|captur(?:e|ing)\s+(?:a\s+)?video|video)\b.*\b(?:screen|display|desktop)\b", True, more="what what's i'm happening record recording recordings screen-record video videos clip activity audio sound without with part area portion whole entire start stop begin tool trigger jump into mode save my", never=r"\bpause\b"),
    Keys("shot", "Press Shift Command 3 for the whole screen, or Shift Command 4 to choose a part of it.", r"\bscreen\s*-?(?:shot(?:s|ting)?|caps?|captures?|grabs?|snips?)\b|\b(?:captur(?:e|ing)|snap(?:ping)?|grab(?:bing)?|tak(?:e|ing)\s+a\s+shot)\b.*\b(?:screen|display|monitor|desktop)\b", True, more="everything entire whole full at", never=r"\b(?:edit|find|where|save|saved|delete|scrolling|video|go|change)\b"),
    Keys("force_quit", "Press Option Command Escape, choose the app and click Force Quit.", r"\bforce\b.*\b(?:quit(?:t?ing)?|clos(?:e|ing)|shut(?:t?ing)?|kill(?:ing)?|exit(?:ing)?|stop)\b|\b(?:quit(?:t?ing)?|clos(?:e|ing)|kill(?:ing)?|shut(?:ting)?|exit(?:ing)?)\b.*\b(?:frozen|froze|freezes|freezing|stuck|unresponsive|respond(?:ing)?|hangs|hanging|crashed|won't)\b|\btask\s+manager\b", True, more="isnt wont doesnt doesn't frozen froze freezes freezing stuck unresponsive respond responding not isn't won't hangs hanging crashed stopped working close down menu task manager when if that's that is"),
    Keys("lock", "Press Control Command Q.", rf"\b(?:lock|secur(?:e|ing))\b.*\b(?:screen|{_MAC}|display|desktop)\b", True, more="secure when before walk away leave leaving desk step stepping immediately instantly", never=r"\b(?:file|folder|note|unlock)s?\b"),
    Keys("quit", "Press Command Q.", r"\b(?:quit(?:t?ing)?|exit(?:ing)?)\b(?=.*\b(?:apps?|applications?|programs?)\b|\W*$|\s+(?:it|this|completely)\b)", True, more="completely fully without mouse clicking menu", never=r"\bfull|\btabs?\b|\bwindows?\b"),
    Keys("minimize_all", "Press Option Command M.", r"\bminimi[sz](?:e|ing)\b.*\b(?:all|every|everything)\b", more="minimize minimizing minimise minimising every everything desktop"),
    Keys("minimize", "Press Command M.", r"\bminimi[sz](?:e|ing)\b", more="minimize minimizing minimise minimising dock into without closing active"),
    Keys("hide_others", "Press Option Command H.", r"\bhid(?:e|ing)\b.*\b(?:others?|except|else|but)\b", True, more="i'm am i using others except but everything every everyone"),
    Keys("hide", "Press Command H.", r"\bhid(?:e|ing)\b.*\b(?:windows?|apps?|applications?|programs?)\b", True, more="you're without closing quitting minimizing i'm am using so it's it not isn't", never=r"\b(?:dock|menu\s+bar|icons?|files?|folders?)\b"),
    Keys("full_screen", "Press Control Command F. The same keys end it.", r"\bfull\s*-?screen\b", more="view expand from windowed normal fullscreen full-screen full mode put turn enter entering exit exiting leave leaving out go going into toggle back end stop get off fill maximize", never=r"\b(?:video|movie|youtube|game|player|apps\s+between)\b"),
    Keys("mission", "Press Control and the up arrow.", r"\bmission\s+control\b|\b(?:see|show|view|display)(?:ing)?\b.*\ball\b.*\bwindows\b", True, more="with while swap switch to all get into see show view display enter trigger activate access every use using"),
    Keys("spotlight", "Press Command Space.", rf"\bspotlight\b|\bsearch(?:ing)?\b.*\b(?:my|the|this|whole|entire)\s+(?:\w+\s+)?{_MAC}$", True, more="hit where for so find something spotlight trigger activate access search searching bar use using file files apps"),
    Keys("emoji", "Press Control Command Space.", r"\b(?:emojis?|emoticons?|smiley(?:s|\s+faces?)?)\b", True, more="inserting typing while picker keyboard pop up go chat message where picker menu panel list viewer insert insert type typing write use using find access trigger put add adding inside message face faces into see show special characters"),
    Keys("settings", "Press Command and the comma key.", r"\b(?:apps?(?:'s|lications?)?|programs?(?:'s)?)\b.*\b(?:settings|preferences)\b|\b(?:settings|preferences)\b.*\b(?:apps?|applications?|programs?)\b", more="go into where via settings preferences access change edit see show specific current menu adjust view"),
    Keys("reopen_window", "Press Shift Command T.", r"\b(?:re-?\s*open|restor|get|bring|recover)(?:e|t?ing)?\b.*\b(?:clos(?:e|ed)|shut|lost)\b.*\bwindow\b|\b(?:re-?\s*open|restor)(?:e|ing)?\b.*\bwindow\b.*\b(?:clos(?:e|ed)|shut)\b", more="last recently that restore recover bring back closed shut lost last recently accidentally accident mistake just i by"),
    Keys("reopen_tab", "Press Shift Command T.", rf"\b(?:re-?\s*open|restor|get|bring|recover|undo|open)(?:e|t?ing)?\b.*\b(?:clos(?:e|ed|ing)|shut|lost|back)\b.*\b{_TAB}\b|\b(?:re-?\s*open|restor|get|bring|recover|open|go|find)(?:e|t?ing)?\b.*\b{_TAB}\b.*\b(?:clos(?:e|ed)|shut|lost|back)\b|\bre-?\s*open(?:ing)?\b.*\b{_TAB}\b", more="find go my way reopen re-open reopening restore restoring recover bring back closed closing shut lost last recent recently accidentally accident mistake just i by previously"),
    Keys("close_all_tabs", "Press Shift Command W. It closes the window with all its tabs.", rf"\bclos(?:e|ing)\b.*\b(?:all|every)\b.*\b{_TAB}\b|\bclos(?:e|ing)\b.*\bwindow\b.*\b(?:all|every)\b.*\btabs\b", more="every"),
    Keys("close_all_windows", "Press Option Command W. It closes all windows of the app in front.", r"\bclos(?:e|ing)\b.*\b(?:all|every)\b.*\bwindows?\b", more="every at"),
    Keys("close_tab", "Press Command W.", rf"\b(?:clos(?:e|ing)|exit(?:ing)?)\b.*\b(?:{_TAB}|windows?)\b", more="not only just using i'm am private incognito entire entirely whole without quitting mouse clicking exit"),
    Keys("private", "Press Shift Command N.", r"\b(?:private|incognito)\b(?:\s+(?:or\s+(?:private|incognito)|browser|browsing|web|safari))*\s+(?:window|tab|mode|browsing|session|browser)s?\b|\b(?:brows\w+|go)\s+(?:privately|incognito)\b", more="private incognito browsing session mode or go going into switch enter use using privately"),
    Keys("new_tab", "Press Command T.", rf"\b(?:new|another|blank|fresh|extra)\s+{_TAB}\b|\bopen(?:ing)?\s+an?\s+{_TAB}\b", more="blank fresh extra", never=r"\blink\b"),
    Keys("new_folder", "Press Shift Command N in Finder.", rf"\b(?:new|another|fresh)\s+(?:folder|directory)\b|\b{_OPEN}\s+an?\s+(?:folder|directory)\b", more="directory fresh finder desktop specific location inside here somewhere", never=r"\b(?:phone|drive|gmail|outlook|mail)\b"),
    Keys("new_window", "Press Command N.", r"\b(?:new|another|second|fresh|extra|separate)\s+(?:browser\s+|finder\s+|safari\s+|app\s+)?windows?\b", more="second fresh extra separate instead not tab finder"),
    Keys("next_tab", "Press Control Tab. With Shift it goes back.", rf"\b{_GO}\b.*\b{_TAB}\b|\b(?:next|previous)\s+{_TAB}\b", more="without clicking them next previous between through among another different other open last back forth left right", never=r"\b(?:windows?|apps?|reopen|new|to\s+my)\b|\bmov\w*\b(?!.*\b(?:between|through|among|to\s+the\s+next)\b)"),
    Keys("switch_windows", "Press Command and the key above Tab. It goes through the windows of the app in front.", rf"\b{_GO}\b.*\bwindows?\b", more="without rotate rotating next previous between through among another different other open last back forth same single one multiple active", never=r"\bfull|\b(?:size|snap|left|right|side|desktop|space|screens?|monitor|display|color|colour|apps\s+and|tabs?)\b|\b(?:mov|chang)\w*\b(?!.*\b(?:between|through|among)\b)"),
    Keys("spaces", "Press Control and the left or right arrow.", rf"\b{_GO}\b.*\b(?:spaces|desktops?|virtual\s+desktops?)\b", True, more="next previous between through among another different other spaces virtual multiple back forth", never=r"\b(?:background|wallpaper|picture|icons?|files?|minimi\w+|windows?|back\s+to)\b"),
    Keys("switch_apps", "Hold Command and press Tab.", rf"\b{_GO}\b.*\b(?:apps?|applications?|programs?)\b|\bapp\s+switcher\b", True, more="next previous between through among another different other open running multiple last back forth switcher", never=r"\b(?:default|icons?|settings|preferences|names?|language|dock|folder|phone|to\s+the)\b"),
    Keys("zoom_reset", "Press Command 0.", r"\b(?:reset(?:ting)?|normal|default|100|actual|original)\b.*\b(?:zoom|size)\b|\bzoom(?:ing)?\b.*\b(?:reset|normal|default|100|actual|original)\b", more="reset resetting normal default 100 percent actual original level back size", never=r"\b(?:font|window|file|text)\b"),
    Keys("zoom", "Press Command and the plus key to zoom in, or Command and the minus key to zoom out.", r"\bzoom(?:ing)?\b.*\bin\b.*\bout\b|\b(?:adjust|chang)(?:e|ing)?\b.*\bzoom\b|\bzoom(?:ing)?\b(?!.*\b(?:in|out|into)\b(?!\s+(?:(?:the|a|my|this)\s+)?(?:browser|safari|chrome|zen)\b))", more="or and adjust adjusting change changing level", never=r"\b(?:meeting|call|link|app|background|camera|mute|join|lens)\b"),
    Keys("zoom_in", "Press Command and the plus key.", r"\bzoom(?:ing)?\s+(?:it\s+|this\s+|the\s+page\s+)?in(?:to)?\b|\bmak(?:e|ing)\b.*\b(?:text|page|words|font|everything|letters|writing)\b.*\b(?:bigger|larger)\b|\b(?:increas|enlarg)(?:e|ing)\b.*\b(?:text|page|zoom)\b", more="bigger larger everything letters writing level size close closer", never=r"\b(?:photo|picture|image|camera|video|timeline|meeting)s?\b"),
    Keys("zoom_out", "Press Command and the minus key.", r"\bzoom(?:ing)?\s+(?:it\s+|this\s+|the\s+page\s+)?(?:back\s+)?out\b|\bmak(?:e|ing)\b.*\b(?:text|page|words|font|everything|letters|writing)\b.*\bsmaller\b|\bdecreas(?:e|ing)\b.*\b(?:text|page|zoom)\b", more="i'm reading smaller everything letters writing level size back", never=r"\b(?:photo|picture|image|camera|video|timeline|meeting)s?\b"),
    Keys("reload_hard", "Press Shift Command R. In Safari it is Option Command R.", r"\b(?:hard|force|full|clean)\b.*\b(?:refresh|reload)(?:ing)?\b|\b(?:refresh|reload)(?:ing)?\b.*\bcache\b", more="hard force full clean without cache clearing ignoring bypass"),
    Keys("reload", "Press Command R.", r"\b(?:refresh|reload)(?:ing)?\b", more="it's when if freezes frozen stuck loading not isn't is using menu again fresh", never=r"\b(?:feed|inbox|rate|token|app|water|memory|skill)\b"),
    Keys("address", "Press Command L.", r"\b(?:address|url|location)\s+(?:bar|field|box)|\bsearch\s+bar\b", more="click on find access use using into jump jumping select highlight focus type typing quickly top", never=r"\b(?:hide|show|move|remove|bottom)\b"),
    Keys("bookmarks", "Press Shift Command B. It shows or hides the bar with your bookmarks.", r"\bbookmarks?\s+(?:bar|toolbar|menu|manager|list|folder)\b|\b(?:see|view|show|open|access|find|get\s+to|bring\s+up)(?:ing)?\s+(?:(?:my|the|all|saved)\s+)*bookmarks\b|^(?:(?:for|to|the|my)\s+)*bookmarks$|\bbookmarks\s+(?:show|appear)", more="bar toolbar menu manager list see view show showing access find get up saved appear"),
    Keys("bookmark", "Press Command D.", r"\bbookmark(?:ing)?\b(?!\s+(?:bar|manager|menu|folder|list))|\b(?:add|sav|mak)(?:e|ing)?\b.*\b(?:bookmarks?|favou?rites)\b", more="add adding favorites favourites current later", never=r"\b(?:view|see|access|find|delete|remove|import|export|word|bookmarks\s+(?:bar|menu|manager))\b"),
    Keys("bold", "Select the words, then press Command B.", r"\bbold(?:ed|ing|en|face)?\b", more="style phrase in put turn write writing type typing use using add apply certain specific part"),
    Keys("italic", "Select the words, then press Command I.", r"\bitali(?:cs?|ci[sz](?:e|ed|ing))\b", more="italic italics italicize italicizing italicized italicise phrase in put turn write writing type typing use using add apply certain specific part"),
    Keys("underline", "Select the words, then press Command U.", r"\bunderlin(?:e|es|ed|ing)\b", more="underline underlines underlined underlining phrase style in put turn write writing type typing use using add adding apply certain specific part"),
    Keys("link", "Select the words, then press Command K.", r"\b(?:hyper\s*-?links?|hyperlinking)\b|^links?$|\b(?:insert|add|mak|put|creat|turn)(?:e|ing)?\b.*\blinks?\b", more="hyperlink hyperlinks insert inserting turn into put in certain specific part", never=r"\b(?:copy|share|zoom|open|bio|instagram|send|website|shareable|file|folder|page)\b"),
    Keys("select_all", "Press Command A.", r"\b(?:select|highlight|mark)(?:ing)?\b.*\b(?:all|everything|entire|whole)\b", True, more="everything content contents entire whole at", never=r"\b(?:bold|copy|delete|column|row|cell|cells|except)\b"),
    Keys("replace", "Press Option Command F. In Word and Google Docs it is Shift Command H.", r"\bfind\b.*\breplac(?:e|ing)\b|\breplac(?:e|ing)\b.*\b(?:words?|text|all)\b", more="find replace replacing search every another with instances"),
    Keys("find_next", "Press Command G. With Shift it goes back.", r"\bnext\b.*\b(?:instance|match|result|occurrence|hit|one)\b|\bfind(?:ing)?\s+next\b", more="of next instance match result occurrence hit search found same"),
    Keys("find", "Press Command F, then type what you look for.", rf"\b(?:search|find|look|locat)(?:e|ing)?\b(?=.*\b(?:words?|phrases?|text|terms?|sentence|name)\b)|\b(?:search|find|look)(?:ing)?\b.*\b(?:in|on|within|inside|through)\s+(?:(?:the|this|my|a|an|whole|entire|long|open|current)\s+)*(?:{_PAGE}|document|doc|pdf|article|text|note|window|here)\b|\bsearch(?:ing)?\s+(?:this|the|a|an)\s+(?:entire\s+|whole\s+)?(?:{_PAGE}|document|doc|pdf|article|note)\b|\bfind\s+(?:box|bar|function|tool)\b", more="look looking locate locating specific certain particular phrase phrases term terms sentence name long article pdf note inside within through box bar function tool", never=r"\b(?:meaning|definition|synonym|rhym\w+|count|author|replace|button|icon|menu|tab|settings?|field|my\s+(?:phone|mac))\b"),
    Keys("save_pdf", "Press Command P, open the PDF menu at the bottom and choose Save as PDF.", r"\b(?:sav|export|print|convert|turn|mak)(?:e|ing)?\b.*\b(?:as|to|into)\s+(?:a\s+)?pdf\b", more="as pdf export exporting convert converting turn into"),
    Keys("save_as", "Press Shift Command S. In some apps that makes a copy, which you then name.", r"\bsav(?:e|ing)\s+(?:(?:it|this|the|a|my|file|document)\s+)*as\b|\bsav(?:e|ing)\b.*\b(?:different|another|new|other)\s+(?:file\s+)?(?:name|copy|version|file)\b|\bsav(?:e|ing)\s+a\s+copy\b", more="export duplicate new under different another other name version copy as", never=r"\b(?:default|template|picture|image|photo|png|jpe?g|word)s?\b"),
    Keys("save", "Press Command S.", r"\bsav(?:e|ing)\b(?=.*\b(?:files?|documents?|docs?|work|project|page|progress|changes|note)\b|\W*$|\s+(?:it|this|something|stuff|what)\b)", True, more="for later store work working progress changes i'm am on what i've done currently quickly", never=r"\b(?:image|picture|photo|video|link|desktop|usb|drive|cloud|icloud|folder|website|money|battery|password)s?\b|\bsave\s+(?:\w+\s+){1,3}to\b"),
    Keys("print", "Press Command P.", r"\bprint(?:ing)?\b(?=.*\b(?:files?|documents?|docs?|page|pdf|article|this|it|something|website|webpage|window|note|email)\b|\W*$)", more="from out my current view article pdf email open current", never=r"\b(?:screen|double|sides?|just\s+one|only|selection|color|colour|black|to\s+a|wireless\w*|scanner|labels?)\b"),
    Keys("redo", "Press Shift Command Z.", r"\bredo(?:ing)?\b|\bundo(?:ing)?\s+an?\s+undo\b", True, more="what action actions change changes step steps mistake edit last just reversed undid undo if i accidentally after messed up did done undone again deleted", never=r"\b(?:kitchen|floor|hair|room|test|exam|homework)\b"),
    Keys("undo", "Press Command Z.", r"\bundo(?:ing)?\b|\brevert(?:ing)?\b|\b(?:tak|revers|go)(?:e|ing)?\b.*\b(?:back\s+)?(?:my\s+|the\s+)?last\s+(?:change|step|action|edit)\b", True, more="if i you revert reverting accidental action actions change changes step steps mistake mistakes edit edits last previous just did what i made make making typed typing accidentally back take go reverse whole paragraph messed up deletion deleted", never=r"\b(?:file|folder|app|update|purchase|email|send|sent|knot|braid|haircut|repost)s?\b"),
    Keys("trash_empty", "Press Shift Command Delete in Finder.", r"\b(?:empty|clear|clean)(?:ing)?\b.*\b(?:trash|bin)\b|\btrash\b.*\bempty\s+it\b", more="find open it to trash bin can out permanently completely", never=r"\b(?:iphone|gmail|mail)\b"),
    Keys("delete_now", "Select it in Finder, then press Option Command Delete. It does not go to the Trash and cannot be brought back.", r"\b(?:permanently|immediately|forever|skip\w*|without)\b.*\bdelet(?:e|ing)\b.*\bfiles?\b|\bdelet(?:e|ing)\b.*\bfiles?\b.*\b(?:permanently|immediately|forever|skip\w*|without|bypass\w*)\b", more="permanently immediately forever skipping skip without trash bypassing bypass going moving sending through delete deleting"),
    Keys("trash", "Select it in Finder, then press Command Delete. It goes to the Trash.", r"\b(?:delet|trash|remov)(?:e|ing)?\b.*\b(?:files?|folders?|directory|finder)\b|\b(?:mov|put|send|throw)(?:e|ing)?\b.*\b(?:to|in|into)\s+(?:the\s+)?(?:trash|bin)\b", more="something things stuff from desktop delete deleting trash remove removing move moving put send throw bin away multiple several many finder selected directory", never=r"\b(?:duplicate|duplicates|usb|temporary|temp|system|cache|email|phone|drive|can't|won't|empty|recover|restore)\b"),
    Keys("rename", "Select it in Finder, press Return and type the new name.", r"\brenam(?:e|ing)\b|\bchang(?:e|ing)\b.*\b(?:file|folder)(?:'s)?\s+name\b|\bchang(?:e|ing)\b.*\bname\b.*\b(?:file|folder)\b", more="rename renaming change changing name selected directory finder item items desktop", never=r"\b(?:multiple|several|many|batch|all|column|variable|sheet|tab|user|account|mac|wifi|speaker|shortcut)\b"),
    Keys("hidden", "Press Shift Command and the period key in Finder. The same keys hide them again.", r"\bhidden\s+(?:files?|folders?|items?|stuff)\b|\b(?:files?|folders?)\b.*\bhidden\b", more="hidden show showing see view reveal revealing unhide find display displaying access toggle toggling option visibility visible turn directory make are finder"),
    Keys("info", "Select it in Finder, then press Command I.", r"\bget\s+info\b|\b(?:info|information|size|details|properties)\b.*\b(?:of|on|for|about)\b.*\b(?:file|folder)\b|\b(?:file|folder)(?:'s)?\s+(?:info|information|size|details|properties)\b", more="info information size details properties see show view check about finder big"),
    Keys("peek", "Select it in Finder, then press Space.", r"\bquick\s*-?look\b|\bpreview(?:s|ing)?\b", more="quick look preview previews previewing at feature see use using without opening it them pdf an app fast finder show", never=r"\b(?:app\b(?!s)|print|link|website|page|email|theme|video)"),
    Keys("line_end", "Press Command and the right arrow. The left arrow goes to the start of the line.", r"\b(?:end|start|beginning|front)\s+of\s+(?:the|a|this|my)\s+line\b", more="end start beginning front line go going jump jumping skip move moving cursor to"),
    Keys("delete_word", "Press Option Delete.", r"\b(?:delet|remov)(?:e|ing)\b.*\bwords?\b", more="letter letters instead just remove delete deleting entire whole full single previous last at time", never=r"\b(?:every|page|document|doc|app|microsoft|from|all)\b"),
    Keys("delete_line", "Press Command Delete. It deletes from the cursor back to the start of the line.", r"\bdelet(?:e|ing)\b.*\blines?\b(?!\s+break)", more="delete deleting entire whole full line at", never=r"\b(?:excel|row|table|page|blank|empty|horizontal)\b"),
    Keys("delete_ahead", "Press Fn Delete.", r"\bforward(?:-|\s+)delet(?:e|ing)\b|\bdelet(?:e|ing)\b.*\b(?:forwards?|to\s+the\s+right|after\s+the\s+cursor|in\s+front\s+of\s+the\s+cursor)\b", more="forward forwards delete deleting right after cursor in front letters characters"),
    Keys("back", "Press Command and the left bracket key.", rf"\b(?:go|going|get|getting|navigat(?:e|ing))\s+back\b.*\b(?:{_PAGE})\b|\b(?:previous|last)\s+(?:{_PAGE})\b", more="back previous last go going navigate", never=r"\b(?:top|google|home|word|document)\b"),
    Keys("forward", "Press Command and the right bracket key.", rf"\b(?:go|going|navigat(?:e|ing))\s+forward\b.*\b(?:{_PAGE})\b", more="forward go going navigate"),
    Keys("cut", "Select it, then press Command X.", r"\bcut(?:ting)?\b(?=\W*$|.*\b(?:text|words?|sentence|paragraph|selection|this|it|something|stuff|line)\b)", never=r"\b(?:video|clip|hair|audio|picture|image|photo|short|down|out|off)s?\b"),
    Keys("copy", "Select it, then press Command C.", r"\bcopy(?:ing)?\b(?=\W*$|.*\b(?:text|words?|sentence|paragraph|selection|this|it|something|stuff|line|link|image|picture|photo|things?)\b)", True, never=r"\bfrom\b|\b(?:cat|style|homework|format\w*)\b"),
    Keys("paste", "Press Command V.", r"\bpast(?:e|ing)\b", True, more="just copied i what here clipboard into in from", never=r"\b(?:tomato|tooth|curry|wallpaper|history|make)\b"),
)  # fmt: skip
_FIREFOX = {"private": "Press Shift Command P.", "reopen_window": "Press Shift Command N."}
_OTHERWISE = {**{(k, app): v for app in ("Zen", "Firefox") for k, v in _FIREFOX.items()}, ("reload_hard", "Safari"): "Press Option Command R."}
_ASKED = tuple((k, re.compile(k.asked, re.I), re.compile(k.never, re.I) if k.never else None, frozenset(k.more.split())) for k in _TABLE)
# Programs with keys of their own: there only what every Mac app and the Mac itself does is answered.
_OWN_KEYS = frozenset({"DaVinci Resolve", "Blender", "Fusion 360", "Fusion", "Code", "Visual Studio Code", "Terminal", "iTerm2", "Ghostty", "Emacs", "Xcode"})
_OFFICE = frozenset({"Microsoft Word", "Microsoft Excel", "Microsoft PowerPoint"})  # "how do I make this bold" is marked there

# What may stand around it.
_FILL = frozenset(
    "it its this that these those them they stuff something thing things the a an my our some any all of on in to for with at up one here there and or is be"
    " i you me we your how do does can could would should just quickly quick fast faster easily easy really actually even maybe only now right again once"
    " text word words sentence paragraph line lines letters selection selected highlighted link links image images picture pictures photo photos title heading"
    " file files document documents doc folder folders item items page pages webpage site website web tab tabs window windows app apps application program programs browser"
    " mac macbook macos computer laptop screen screens display monitor desktop safari chrome zen firefox finder notes"
    " take taking make making get getting do doing open opening create creating start starting use using go so real very please about thanks current whole entire full single specific particular certain active whole new another"
    " like literally still own super then way instead via".split()
)  # fmt: skip
_WORDS_BEFORE = frozenset(
    "hey hi hello ok okay so um uh er hmm well wait and also but please sorry quick question tantis tentis yo oh like just actually"
    " u can could would will may might you i we someone somebody anyone be able possible it is there a an the any some do does did know remember forgot forget wondering wonder was were am i'm"
    " tell show teach explain give share remind help let guide walk demonstrate describe provide find figure out learn see say ask mind sharing telling showing explaining giving helping reminding providing"
    " me my us to with on about of for through what what's whats is are which how where that these if kind enough kindly so as good best easiest fastest quickest simplest quick fast easy simple right correct"
    " want need like love don't dont not sure idea have has no trying try steps step process method way ways option anyone's exactly again".split()
)  # fmt: skip
_HOW = re.compile(r"\b(?:how\s+(?:(?:do|can|could|would|should|did|does|might|will)\s+(?:i|you|one|we|people)|to|i\s+(?:can|could|do|would)|you\s+(?:can|do)|(?:am\s+i|are\s+you)\s+supposed\s+to|come\s+i)|(?:way|ways|steps|trick)\s+(?:to|of|for))\b", re.I)
_KEY = re.compile(
    r"\b(?:(?:mac|quick|fast)\s+)?(?:(?:keyboard|key|hot|short)\s*-?\s*)*(?P<sure>short\s*-?cuts?|hot\s*-?keys?|key\s*strokes?|key\s*binds?|key\s+(?:combos?|combinations?|commands?)|keyboard\s+(?:commands?|combos?|combinations?|trick)|keys|key|commands?|buttons?|keyboard)\b(?:\s+(?:combos?|combinations?|commands?|shortcuts?|sequence))?",
    re.I,
)  # fmt: skip
_SURE = re.compile(r"short|hot|combo|combination|stroke|bind|keyboard|commands?$|keys$", re.I)
_PRESSES = re.compile(r"\b(?:(?:do|should|can|must|would|could|to|that|will|let|lets|allow|allows|does|for)\s+)*(?:i\s+|you\s+|me\s+|we\s+)?(?:have\s+to\s+|need\s+to\s+)?(?:press|hit|push|hold|type|click|use|used|tap)(?:\s+(?:down|on))?\s+(?:to|for|if\s+i\s+want\s+to|when\s+i\s+want\s+to|in\s+order\s+to)\b", re.I)
_WHAT = re.compile(r"\b(?:what|what's|which|how|is\s+there|are\s+there|any)\b", re.I)
_ORDER = re.compile(r"^(?:please\s+)?(?:press|hit|push|click|tap|use|do|run|open|type|send|add|create|make|set|change|assign|go|find|look|search|close|delete|remove|write|play)\b", re.I)
_APP = {"safari": "Safari", "zen": "Zen", "firefox": "Firefox", "chrome": "Google Chrome", "finder": "Finder"}


def asked(text: str) -> tuple[Keys, str, bool] | None:
    """What is asked for, the app that was named, and whether keys were asked for in so many words."""
    if not 5 < len(text) <= 180 or "\n" in text.strip():
        return None
    said = " ".join(text.replace("’", "'").split())
    said = re.sub(r"[^\w\s'&%-]+", " ", re.sub(r"\b(what|that|there)s\b", r"\1's", said, flags=re.I))
    said = " ".join(re.sub(r"\b(?:u+m+|u+h+|e+r+m*|h+m+|i\s+mean|you\s+know)\b", " ", said, flags=re.I).replace("&", " and ").split())
    if _ORDER.match(said):
        return None
    how, key = _HOW.search(said), _KEY.search(said)
    if not key and (m := _PRESSES.search(said)) and re.search(r"\bwhat\b", said[: m.start()], re.I):
        key = m  # "what do I press to undo"
    keys = key is not None and (key.re is _PRESSES or _SURE.search(key["sure"]) is not None or _WHAT.search(said[: key.start()]) is not None or not key.start())
    starts = [m.start() for m in (how, key if keys else None) if m]
    if not starts:
        return None
    if keys and key.re is not _PRESSES and re.fullmatch(r"commands?|keys?|buttons?|keyboard", key["sure"], re.I) and key.start() and not _WHAT.search(said) and not re.search(r"\b(?:tell|let|give|show|share|provide|know)\b", said[: key.start()], re.I):
        return None  # "press the copy button", "the command to copy": an order, or a piece of one
    lead, rest = said[: min(starts)], said[min(starts) :]
    before = [w for w in lead.lower().split() if w not in _WORDS_BEFORE]
    if before and keys and not how:
        rest, before = said, []  # "bold shortcut", "copy and paste keyboard shortcut"
    if before:
        return None
    rest = _KEY.sub(" ", _HOW.sub(" ", rest)) if keys else _HOW.sub(" ", rest)
    if keys:
        rest = _PRESSES.sub(" ", rest)
    rest = " ".join(re.sub(r"\b(?:without|with|using|not)\s+(?:using\s+)?(?:the|my|a)\s+(?:mouse|trackpad|keyboard)\b", " ", rest, flags=re.I).split())
    if not re.search(r"\b(?:search|find|lock|secur)", rest, re.I):
        rest = re.sub(r"\s+(?:on|in|with)\s+(?:(?:a|an|my|the|this)\s+)?(?:mac(?:\s*book|\s*os)?|computer|laptop)$", "", rest, flags=re.I)
    words = [w.strip("'-") for w in rest.lower().split()]
    if not words:
        return None
    named = next((_APP[w] for w in words if w in _APP), "")
    for k, rx, never, more in _ASKED:
        if rx.search(rest) and not (never and never.search(rest)):
            own = _OWN[k.name]
            if all(w in _FILL or w in more or w in own or keys and w in _WORDS_BEFORE for w in re.findall(r"[\w']+", rest.lower())):
                return k, named, keys
    return None


def _forms(k: Keys) -> frozenset[str]:
    """The words that a pattern itself may take, whatever its ".*" let through."""
    out = set()
    for stem in re.findall(r"[a-z]{3,}", re.sub(r"\\[a-zA-Z]", " ", k.asked + " " + _PART + " " + _SNAP).lower()):
        out |= {stem, stem.rstrip("s"), stem + "e", stem + "ing", stem + "ping", stem + "ting", stem + "s", stem + "es", stem + "ed", stem + "ped", stem + "shot", stem + "shots"}
    return frozenset(out | set(k.more.split()))


_OWN = {k.name: _forms(k) for k in _TABLE}


def answer(text: str, app: str | None = None) -> str | None:
    """The answer to a question for keys, or None when it is no such question, or one that is better shown in the program in front."""
    if (got := asked(text)) is None:
        return None
    k, named, keys = got
    app = named or app or ""
    if app in _OWN_KEYS and not k.everywhere or app in _OFFICE and not keys and not k.everywhere:
        return None
    return _OTHERWISE.get((k.name, app), k.said)
