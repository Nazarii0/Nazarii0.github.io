"""Чи віддають ці сайти лінію звичайному серверу. Лише читання, без входу й без обходу захисту."""
import json, urllib.request, urllib.error
Q = "query GetSportsFixtures($first: Int, $sports: Sports, $searchType: SportsSearchType!, $language: Language) { sportsFixtures: sportsFixturesV2(first: $first, sports: $sports, searchType: $searchType, language: $language) }"
def go(name, url, body=None):
    r = urllib.request.Request(url, json.dumps(body).encode() if body else None, {"content-type": "application/json", "user-agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(r, timeout=20) as x: t = x.read(); print("##", name, x.status, len(t), t[:150])
    except urllib.error.HTTPError as e: print("##", name, e.code, e.read()[:200])
    except Exception as e: print("##", name, repr(e)[:200])
go("shuffle", "https://shuffle.com/main-api/graphql/sports/graphql-sports", {"operationName": "GetSportsFixtures", "variables": {"first": 5, "sports": "SOCCER", "searchType": "UPCOMING_ONLY", "language": "en"}, "query": Q})
go("stake", "https://stake.com/sports/home")
go("gamdom", "https://sb.gamdom.onebittech.com/")
go("1win", "https://1win.com/")
go("gamdom-api", "https://api.gamdom.onebittech.com/api/partidos?IdInstanciaTorneo=30&IdProveedor=20&Modo=W")
# 
