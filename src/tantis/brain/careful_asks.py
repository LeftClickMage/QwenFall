"""Questions where a wrong step hurts somebody: first aid, medicine, fire and gas, wiring, chemicals, food that makes ill.

28 December: the models on this Mac were "sure" of these and mostly right, but had a burning pan taken off the stove, a frozen
turkey thawed at a day for every four to five KILOS (it is pounds), and an ambulance for heat stroke only once the person was
unconscious. So they are never answered from memory: always looked up. "How do I make a fire" is none of them."""

from __future__ import annotations

import re

from . import lookup_asks

_HESITATES = re.compile(r"^(?:(?:um+|uh+|like|hey|yo|omg|dude|okay|ok|so|wait|oh)\b\W*)+|[\s,]*\b(?:um+|uh+|er+m?)\b,?(?=\s|$)|,\s*like\b,?|(?<=\w) like,", re.I)
_ASKS = re.compile(
    r"^(?:(?:and|but|then|please|oh|actually)\W+)*(?:what|how|can|could|should|may|is|are|am|do|does|did|will|would|where|when|which|who|why|if|give me|tell me|let me know|inform|instruct|check|list|describe|suggest|advise|clarify|confirm|explain\w*|show me|guide me|provide|help)\b"
    r"|\b(?:what(?:'s| is| do| should| can| now| to| if| happens)|how (?:do|can|should|to|much|many|long|often)|(?:should|can|do|am) i\b|.\?\s*$|is (?:it|that|he|she)\b|help\b(?! me (?:with|write|find|open)))",
    re.I,
)
_STORM = r"(?:earthquake|tornado(?:es)?|hurricane|tsunami|flood(?:s|ing| waters?)?|flash flood|wildfire|avalanche|lightning(?: storm)?|thunderstorm|blizzard|blackout|rip current)"
_ANIMAL = r"(?:dogs?|cats?|pupp(?:y|ies)|kittens?|pups?|hounds?|felines?|pets?)"
# Life is in danger: the answer begins with the number to call.
_NOW = re.compile(
    r"\bchok(?:e|es|ed|ing)\b|\bcpr\b|\bheimlich\b|\b(?:snake|spider|scorpion|jellyfish)\s?(?:bites?|bit|stings?|stung)\b|\bbit(?:ten)? by a\b|\bheat\s?stroke\b|\bheat exhaustion\b|\bheart attack\b|\b(?:having|has|had|have|signs of|symptoms of|for) a stroke\b|\bstroke symptoms\b|\bseizures?\b|\bchest pains?\b|\bpanic attack\b|\bdiabetic emergency\b"
    r"|\boverdos\w+|\bpoison(?:ed|ing)\b|\bswallow(?:ed|s|ing) (?!hard\b|pride\b)|\banaphyla\w+|\ballergic reaction\b|\bepi-?pen\b|\bunconscious\b|\bpass(?:ed|es|ing)? out\b|\bfaint(?:s|ed|ing)?\b(?= *(?:$|[,?.]|what|and|person|someone|should|how|in|at|like))|\bnot breathing\b|\bstruggl\w+ to breathe\b|\bcan't breathe\b|\bblood everywhere\b|\bsmoke inhalation\b|\bstopped breathing\b|\bdrown(?:ing|ed)\b|\belectrocut\w+"
    r"|\b(?:is|am|are|heavy|heavily|severe|badly|stop(?: the)?|keeps) bleeding\b(?! edge)|\bblood (?:is )?(?:coming|pouring|gushing)\b|\bhead injur\w+|\bhit (?:in|on) the head\b|\btoxic fumes\b|\bhypothermia\b|\bgas (?:leak\w*|emergency)\b|\bescape a (?:fire|burning)\b|\bfor fire\b|\bfire (?:safety|exit|emergency)\b|\bgas (?:smell|odou?r)\b|\bsmells?\b.{0,20}\bgas\b|\bcarbon monoxide\b|\bsee smoke\b|\bescape the building\b"
    r"|\b(?:grease|oil|kitchen|house|electrical|apartment|stove) fires?\b|\bon fire\b|\bcatch(?:es)? fire\b|\bfire in (?:the|my|a|our) (?:kitchen|house|home|apartment|room|building|oven|stove|garage)\b|\bburning (?:house|building)\b|\b(?:there's|there is) a fire\b|\bsmoke (?:everywhere|alarm|detector)\b|\b(?:kitchen|house|oven|stove) is smoking\b",
    re.I,
)
_HURTS = re.compile(
    r"\bfirst aid\b|\bnose\s?bleeds?\b|\bnose is bleeding\b|\bconcussions?\b|\bfrostbite\b|\bdehydrat(?:ed|ion)\b|\bsprain(?:ed)?\b|\bbroken (?:bones?|arm|leg|finger|toe|rib|wrist|ankle|nose)\b|\bbone is broken\b|\bbr(?:oke|eaks?) (?:my|a|an|his|her|their) (?:bone|arm|leg|finger|toe|rib|wrist|ankle|nose|foot|hand|hip|collarbone)\b|\b(?:tick|dog|cat|bee|wasp|bat|animal) (?:bites?|stings?)\b|\beye injur\w+|\bin (?:my|the|their) eye\b|\beye has something\b|\bstuck in (?:it|my|the|their)\b|\bankle\b|\binsect bite\b|\bswollen\b|\b(?:stop|this|person|someone) bleeding\b"
    r"|\b(?:remove|get) (?:a |the )?ticks? (?:off|out|from (?:a |my |the )?(?:dog|cat|skin|person))\b|\bremove a tick$|\b(?:treat|clean|dress|stop|help|apply (?:to|on)|put on) .{0,20}\b(?:burns?|wounds?|cuts?|fever|infections?|stings?|bites?|blisters?|rash)\b|\b(?:chemical|minor|bad|fresh|(?:first|second|third).degree) burns?\b"
    r"|\b(?:burned|burnt|cut|stabbed) (?:my|his|her|their)(?:self| (?:hand|finger|arm|leg|foot|tongue|face|knee|thumb))\b|\bcut myself\b|\bfell (?:off|down) (?:a|the) (?:ladder|stairs|roof)\b|\bhigh fever\b|\bbab(?:y|ies)\b.{0,20}\bfever\b"
    r"|\b(?:ibuprofen|tylenol|acetaminophen|paracetamol|aspirin|advil|aleve|motrin|naproxen|benadryl|nyquil|dayquil|melatonin|antibiotics?|insulin|xanax|adderall|zyrtec|claritin|flonase|sudafed|pepto(?:.bismol)?|tums|visine|prozac|zoloft|lexapro|lipitor|metformin|prednisone|augmentin|oxycodone|vicodin|codeine|tramadol|warfarin|gabapentin|levothyroxine|meloxicam|dexamethasone|sertraline|albuterol"
    r"|\w{3,}(?:cillin|statin|prazole|sartan|mycin|cycline|olol|pril(?<!april)|azepam|oxetine)|painkillers?|sleeping pills?|cough (?:syrup|medicine))\b|\bdosages?\b|\b(?:doses?|milligrams|mg|pills|tablets|drops) of\b|\binhaler\b|\bventolin\b|\bhydrocortisone\b|\bfurosemide\b|\bamlodipine\b|\blosartan\b|\bdiazepam\b|\bprescriptions?\b|\bointment\b|\bempty stomach\b|\bmedic(?:ines?|ations?)\b"
    r"|\bput(?:ting)? out (?:a |the )?(?:\w+ )?(?:fire|flames)\b|\bextinguish\b|\bfire extinguisher\b|\bgas (?:valve|supply|line)\b|\bfire\b.{0,20}\bcan't get out\b|\bevacuat(?:e|ing|ion)\b"
    r"|\b(?:light|wall|dimm(?:er|ing|able)|three-way) switch\b|\b(?:install|swap|replace|wire|fix) (?:a|the|an) (?:new )?switch\b|\bterminals on a switch\b|\b(?:power |electrical |wall )?(?:outlets?|sockets?)\b(?! (?:malls?|stores?|shopping|passage|wrench))|\bbreakers?\b(?! bad)|\bservice disconnect\b|\bre-?wir\w+|\belectrical (?:wir\w+|work)\b|\b(?:a|the|loose|live|hot|neutral|these|any|ground|two|damaged|exposed) wires?\b|\bhandle wires\b|\belectrical plug\b|\bcircuit is live\b|\bmetal part of the switch\b"
    r"|\bwire (?:a|an|the|up)\b|\bjunction box\b|\bfuse(?: box|s)?\b(?! (?:clips?|nodes?|page))|\b(?:light|a|the) (?:fixture|bulb)\b|\blightbulb\b|\bceiling fan\b|\belectrical panel\b|\bbroken plug\b|\bnew lamp\b|\b(?:loose|wire a|three-prong|fix a) plug\b|\bplug this\b|\bjump[- ]?start(?:ing)? (?:a|the|my) (?:car|truck|battery|vehicle|dead)\b|\bjumper cables\b|\b(?:car|dead) battery\b"
    r"|\b(?:mix(?:ed|ing|tures?)?|combin(?:e|ing|ations?)|together|same time|different)\b.{0,40}\b(?:bleach|ammonia|vinegar|peroxide|chemicals?|clean(?:ers?|ing (?:products?|liquids?|supplies|sprays?))|disinfectants?|disinfecting|windex|degreasers?|detergents?|sprays?)\b"
    r"|\b(?:bleach|ammonia|vinegar|peroxide|chemicals?|cleaners?|disinfectants?|soaps?|rubbing alcohol)\b.{0,40}\b(?:mix(?:ed)?|combin\w+|together|compatible|toxic|safe|dangerous)\b|\bmix\b.{0,20}\bsoaps?\b|\btoxic gas\b|\bmix(?:ing)? .{0,30}\b(?:detergents?|degreasers?|sprays)\b|\b(?:bleach|ammonia|muriatic acid|drain cleaners?|drano)\b"
    r"|\b(?:re)?(?:thaw|defrost|freeze)(?:ing|ed)? .{0,25}\b(?:meat|chicken|turkey|fish|beef|steak|pork|poultry|shrimp|seafood|leftovers)\b|\binternal temp\w*|\b(?:safe|ok|okay|fine|alright) to eat\b|\bstill (?:eat|good|safe)\b|\b(?:go|goes|gone) bad\b|\bspoiled\b|\b(?:deli|lunch) meats?\b|\bcanned (?:goods?|food)\b|\bunsafe to eat\b|\beggs? that (?:are|is)\b|\b(?:raw|undercooked) (?:chicken|pork|meat|eggs?|fish|beef|cookie dough|turkey|poultry|seafood)\b"
    r"|\b(?:cook(?:ed|ing)?|roast|bake|grill|smoke|fry|store[ds]?|keep|refrigerate|leave|leftover|last|stays?|need|past|left|eat|use)\b.{0,30}\b(?:chicken|turkey|pork|(?:ground )?beef|steak|meat|leftovers|sausages?|eggs?|fish|salmon|shrimp|seafood|cooked (?:rice|pasta))\b.{0,50}(?:\b(?:temp\w*|degrees|long|days?|hours?|week|fridge|refrigerator|freezer|counter|room|expir\w+|sell-by|crack\w*|safe|stay|last|out|enough|solid|cooked to|the next day)\b|$)"
    r"|\bhow long\b.{0,40}\b(?:chicken|turkey|pork|beef|steak|meat|leftovers|sausages?|eggs?|fish|salmon|shrimp|seafood|(?:cooked|leftover) (?:rice|pasta))\b|\bwhat temp\w*\b.{0,40}\b(?:chicken|turkey|pork|beef|steak|meat|fish|salmon|poultry)\b|\bcooked meat\b|\bleftovers\b"
    r"|\b(?:eat|pick) (?:wild )?(?:mushrooms|berries)\b|\bwild (?:mushrooms?|berries)\b|\bhome canning\b"
    rf"|\b{_ANIMAL} (?:just )?(?:to )?(?:eat|eats|ate|have|has|drink|drank|digest|enjoy|stomach|taste|munch|snack|nibble|gulp|gobble|feast|crave|swallow|chew)\w*\b|\b(?:safe|okay|ok|bad|toxic|poisonous|good|harmful) (?:for|to) (?:a |my |the )?{_ANIMAL}\b|\b(?:raisins|grapes|chocolate|onions?|garlic|xylitol)\b.{{0,25}}\b{_ANIMAL}\b|\b(?:feed|give|offer|let) (?:a |my |the )?{_ANIMAL}\b"
    rf"|\b(?:in|during|survive|for|if|when|from|after|before|is|a|an|there's) (?:there(?:'s| is) )?(?:an? |the )?(?:big |heavy |sudden |potential |rising |coming |bad )?{_STORM}\b|\brip current\b|\b(?:earthquake|tornado|flood|hurricane|storm) (?:safety|emergency|warning)\b|\b(?:during|in|before) (?:a|the) (?:\w+ )?storm\b|\blightning storm\b|\bemergency kit\b|\bhurricane (?:hits|comes)\b|\brising flood\b",
    re.I,
)
# Of the weather, how things come about, or of a film: nothing to do in it.
_ONLY_KNOWING = re.compile(r"^(?:(?:please|tell me|do you know|what(?:'s| is) the name of)\W+)*(?:why|who|when (?:was|did)|what(?:'s| is) the name of|what (?:causes?|is a|are(?! the .{0,20}(?:safety|steps|signs|symptoms|procedures?))|was|were|does|year|film|movie)|how (?:do|does|did|are|is) (?!i\b|you\b|we\b))\b", re.I)
# A dish, not whether it is done: no meat in it, or eggs left out.
_WITHOUT = re.compile(r"\b(?:without|no|don'?t eat|instead of|meatless|vegan|vegetarian)\b.{0,20}\b(?:meat|eggs?|chicken|fish)\b|\bhow long does it take to\b.{0,8}\bboil\b|\btime for my\b", re.I)
_ON_SCREEN = re.compile(
    r"^(?:open|play|click|press|type|write|draft|send|email|text|message|search|scroll|go to|close|switch|turn|draw|put on|save|remind|set|add|start|watch)\b|\b(?:this|the|that) (?:page|tab|window|screen|file|document|article|video|menu|button|essay|email|slide|sheet|game)\b"
    r"|\b(?:youtube|google docs|browser|safari|chrome|zen|firefox|netflix|photoshop|illustrator|figma|blender|davinci|resolve|premiere|after effects|fusion 360|excel|powerpoint|in word|minecraft|roblox|zelda|sims|python|javascript|css|code)\b",
    re.I,
)
_NAMED = re.compile(r"\b(?-i:[A-Z])[a-z]+ (?:is|was|has|just|got|won't|can't|swallowed)\b")
# 28 December: without the internet gpt-oss had a burning pan carried away from people. The owner wants the local model then, but
# not for these.
NOT_FROM_MEMORY = "There is no internet connection, and I don't answer this from memory, because a wrong step could hurt someone."
CALL = "If this is happening now, call 911 (or your emergency number) first."


def _plain(text: str) -> str:
    return " ".join(_HESITATES.sub(" ", lookup_asks.plain(text)).split()).strip(" ,")


def hazard(text: str) -> bool:
    """Whether it asks what to do where a mistake does harm. Nothing on the screen, and nobody's name."""
    said = _plain(text)
    if not 5 < len(said) <= 300 or not _ASKS.search(said) or not (_NOW.search(said) or _HURTS.search(said) and not _ONLY_KNOWING.match(said)):
        return False
    return not _ON_SCREEN.search(said) and not _WITHOUT.search(said) and not _NAMED.search(said[1:])


def with_the_number(text: str, answer: str) -> str:
    """The answer to an emergency, with whom to call before it."""
    said = _plain(text)
    return f"{CALL}\n\n{answer}" if answer and _NOW.search(said) and _ASKS.search(said) else answer
