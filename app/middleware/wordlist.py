# Whole-word matches only. Words that are also names, titles or news terms
# ("Moby Dick", "Philip K. Dick", "rape case verdict") are deliberately left
# out: blocking a legitimate question is worse than letting one through.
BANNED_WORDS: set[str] = {
    "fuck", "fucker", "fucking", "fucked", "fucks",
    "shit", "shitting", "shitter", "shitted",
    "ass", "asshole", "asses",
    "bitch", "bitches", "bitching",
    "cunt", "cunts",
    "pussy", "pussies",
    "whore", "whores",
    "slut", "sluts",
    "bastard", "bastards",
    "twat", "twats",
    "wank", "wanker", "wankers",
    "piss", "pissed", "pisser",
    "porn", "porno",
    "nigger", "nigga",
    "faggot", "fag",
    "dyke",
    "chink",
    "kike",
    "tranny",
}
