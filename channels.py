"""Pick and rank the stories that suit each of the two X accounts.

Edit the word lists to change what each timeline shows.
"""
import re

MAX_AGE_HOURS = 96
LIMIT = 40
PER_SOURCE = 7


def rx(words):
    return re.compile(rf"\b(?:{words})\b", re.I)


# Never shown: grim, political, shopping, sport, games and filler.
BLOCK = rx(r"dies?|died|dead|deaths?|kill(?:s|ed|ing|er)?|murder\w*|stabbed|shoot(?:s|ing)?|shot|hunt(?:ing|ers?)|"
           r"war|military|attack(?:s|ed)?|crash\w*|fatal\w*|abuse\w*|assault|cruel\w*|porn|sex|suicide|cancer|"
           r"arrest\w*|charged|lawsuit|court|judge|police|trial|fraud\w*|ban(?:s|ned)?|fines?|"
           r"trump|vance|biden|congress|senat\w*|election|minister|government|governor|policy|politic\w*|tariff\w*|cop3\d|"
           r"deals?|sales?|discount|coupon|price|stocks?|shares|review|buying|shop(?:ping)?|"
           r"nfl|nba|nhl|mlb|playoffs?|quarterback|coach|touchdown|where to watch|"
           r"codes?|games?|gamers?|gaming|fortnite|roblox|twitch|streamer|influencer|youtuber|mrbeast|gta|"
           r"insurance|rare earths?|what does|before buying|good news in history|spill|seizure|trade|crisis|grim|concerns?|malfunction|poison|wrongful\w*|cancel\w*|"
           r"horoscope|dear abby|quiz|podcast|newsletter|sponsored|crossword|obituary|opinion|how to|country diary")

CHANNELS = {
    "interestingaf": {
        # Subjects the account is about. A story needs at least one in its headline.
        "subject": rx(r"discover\w*|ancient|fossils?|mammoth|dinosaurs?|archaeolog\w*|tomb|shipwreck|"
                      r"scientists?|researchers?|space|nasa|planet|moon|mars|asteroid|comet|galax\w*|telescope|"
                      r"astronomers?|exoplanets?|universe|unearth\w*|neanderthals?|batter(?:y|ies)|mosaics?|"
                      r"black hole|robot\w*|invent\w*|volcano\w*|aurora|eclipse|quantum|laser\w*|brain|dna"),
        # Words that make a story more striking.
        "wow": rx(r"first(?:[- ]ever| time)?|rare\w*|strange\w*|weird\w*|bizarre|myster\w*|secrets?|hidden|"
                  r"reveal\w*|uncover\w*|found|giant|tiny|oldest|largest|biggest|deepest|fastest|record\w*|"
                  r"finally|unearth\w*|invent\w*|for the first|never|stunning|incredible|unbelievable|\d[\d,]*[- ](?:million[- ])?year[- ]old|world'?s"),
    },
    "amazingnature": {
        "subject": rx(r"animals?|wildlife|species|birds?|whales?|dolphins?|sharks?|fish|turtles?|insects?|bees?|"
                      r"butterfl\w+|spiders?|snakes?|frogs?|lizards?|octopus\w*|squid|seals?|otters?|penguins?|"
                      r"owls?|eagles?|parrots?|bears?|wol(?:f|ves)|tigers?|lions?|leopards?|elephants?|rhinos?|"
                      r"giraffes?|gorillas?|chimpanzees?|monkeys?|pandas?|koalas?|deer|reindeer|fox(?:es)?|"
                      r"manatees?|caribou|bats?|finch(?:es)?|quail|mammals?|amphibians?|reptiles?|salamanders?|"
                      r"orchids?|plants?|worms?|beetles?|mosquito\w*|baboons?|rangers|"
                      r"cats?|dogs?|corals?|reefs?|forests?|trees?|flowers?|fung\w+|mushrooms?|rivers?|oceans?|"
                      r"glaciers?|volcano\w*|aurora|waterfalls?|nature|rainforests?"),
        "wow": rx(r"first(?:[- ]ever| time)?|rare\w*|new species|rediscover\w*|return\w*|comeback|recover\w*|"
                  r"rebound\w*|rescue\w*|saved?|born|birth|hatch\w*|thriv\w*|protect\w*|restor\w*|"
                  r"reappear\w*|tallest|surprising\w*|strange\w*|spotted|caught on|camera|footage|photos?|pictures?|stunning|amazing|incredible|"
                  r"giant|tiny|oldest|largest|biggest|record\w*|secrets?|reveal\w*|discover\w*|extinction"),
    },
}
GOOD = rx(r"rediscover\w*|return\w*|comeback|recover\w*|rebound\w*|rescue\w*|saved?|born|thriv\w*|"
          r"restor\w*|protect\w*|success\w*|breakthrough|hope\w*|first[- ]ever|back from")


def score(item, channel, now):
    """0 means the story does not belong in this channel."""
    title = item["title"].replace("’", "'")
    text = f"{title} {item['summary']}"
    age = (now - item["time"]) / 3600 if item["time"] else None
    if age is None or age > MAX_AGE_HOURS or item["lang"] != "en" or BLOCK.search(title):
        return 0
    subject = channel["subject"].findall(title)
    if not subject:
        return 0
    wow_title = len(set(m.lower() for m in channel["wow"].findall(title)))
    wow_text = len(set(m.lower() for m in channel["wow"].findall(text)))
    # The headline itself has to be striking or good news, not just the small print.
    if not (wow_title or GOOD.search(title)):
        return 0
    points = 2 * min(len(subject), 2) + 3 * min(wow_title, 3) + min(wow_text, 3)
    points += 3 * bool(GOOD.search(title)) + 2 * bool(item["image"]) + 2 * min(len(item["also"]), 2)
    return round(points - age / 12, 2)  # half a day of age costs one point


def words(title):
    return set(re.findall(r"\w{4,}", title.lower()))


def pick(items, now):
    out = {}
    points_for = {key: [score(i, c, now) for i in items] for key, c in CHANNELS.items()}
    for key in CHANNELS:
        # A story goes to one account only, the one it suits best, so it is not posted twice.
        ranked = sorted(((p, n) for n, p in enumerate(points_for[key])
                         if p >= max(other[n] for other in points_for.values())), reverse=True)
        chosen, seen, per_source = [], [], {}
        for points, n in ranked:
            item, bag = items[n], words(items[n]["title"])
            if points <= 0 or len(chosen) == LIMIT:
                break
            if per_source.get(item["source"], 0) >= PER_SOURCE or \
                    any(len(bag & old) >= 0.6 * max(len(bag), 1) for old in seen):
                continue
            per_source[item["source"]] = per_source.get(item["source"], 0) + 1
            seen.append(bag)
            chosen.append({**item, "score": points})
        out[key] = chosen
    return out
