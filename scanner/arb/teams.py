"""Повні назви команд NBA, NFL і NHL. Polymarket пише лише прізвисько («Spurs»), а Kalshi лише місто («San Antonio»)."""
from __future__ import annotations

LEAGUES = {
    "nba": "Atlanta Hawks|Boston Celtics|Brooklyn Nets|Charlotte Hornets|Chicago Bulls|Cleveland Cavaliers|Dallas Mavericks|"
           "Denver Nuggets|Detroit Pistons|Golden State Warriors|Houston Rockets|Indiana Pacers|Los Angeles Clippers|"
           "Los Angeles Lakers|Memphis Grizzlies|Miami Heat|Milwaukee Bucks|Minnesota Timberwolves|New Orleans Pelicans|"
           "New York Knicks|Oklahoma City Thunder|Orlando Magic|Philadelphia 76ers|Phoenix Suns|Portland Trail Blazers|"
           "Sacramento Kings|San Antonio Spurs|Toronto Raptors|Utah Jazz|Washington Wizards",
    "nfl": "Arizona Cardinals|Atlanta Falcons|Baltimore Ravens|Buffalo Bills|Carolina Panthers|Chicago Bears|"
           "Cincinnati Bengals|Cleveland Browns|Dallas Cowboys|Denver Broncos|Detroit Lions|Green Bay Packers|Houston Texans|"
           "Indianapolis Colts|Jacksonville Jaguars|Kansas City Chiefs|Las Vegas Raiders|Los Angeles Chargers|"
           "Los Angeles Rams|Miami Dolphins|Minnesota Vikings|New England Patriots|New Orleans Saints|New York Giants|"
           "New York Jets|Philadelphia Eagles|Pittsburgh Steelers|San Francisco 49ers|Seattle Seahawks|"
           "Tampa Bay Buccaneers|Tennessee Titans|Washington Commanders",
    "nhl": "Anaheim Ducks|Boston Bruins|Buffalo Sabres|Calgary Flames|Carolina Hurricanes|Chicago Blackhawks|"
           "Colorado Avalanche|Columbus Blue Jackets|Dallas Stars|Detroit Red Wings|Edmonton Oilers|Florida Panthers|"
           "Los Angeles Kings|Minnesota Wild|Montreal Canadiens|Nashville Predators|New Jersey Devils|New York Islanders|"
           "New York Rangers|Ottawa Senators|Philadelphia Flyers|Pittsburgh Penguins|San Jose Sharks|Seattle Kraken|"
           "St. Louis Blues|Tampa Bay Lightning|Toronto Maple Leafs|Utah Mammoth|Vancouver Canucks|Vegas Golden Knights|"
           "Washington Capitals|Winnipeg Jets",
}
TWO_WORDS = ("Trail Blazers", "Blue Jackets", "Red Wings", "Maple Leafs", "Golden Knights")


def _index(teams: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for full in teams.split("|"):
        nick = next((n for n in TWO_WORDS if full.endswith(n)), full.rsplit(" ", 1)[-1])
        city = full[:-len(nick) - 1]
        for k in {full, nick, city, f"{city} {nick[0]}", city.replace("Los Angeles", "LA") + " " + nick}:
            k = k.lower()
            # Два клуби з одного міста: «New York» нікого не означає, а «New York I» означає.
            out[k] = None if k in out and out[k] != full else full
    return out


INDEX = {k: _index(v) for k, v in LEAGUES.items()}


def full_name(league: str, name: str) -> str:
    """Повна назва, а для невідомої чи неоднозначної назви порожній рядок: такий матч пропускаємо."""
    return (INDEX[league].get(name.strip().lower()) or "") if league in INDEX else name.strip()
