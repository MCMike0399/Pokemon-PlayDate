"""One saved-leg driver for each Kanto starter.

Each driver walks a different column of the reviewed Pallet Town row. The
recovery runner preflights those cells and replays the command list.
"""

STARTERS = ('charmander', 'squirtle', 'bulbasaur')
COLUMNS = {'charmander': 6, 'squirtle': 7, 'bulbasaur': 8}
ZONE = 'pallet_town'
START_X = 5
ROW_Y = 6


def leg_for(starter):
    if starter not in COLUMNS:
        raise ValueError('starter must be charmander, squirtle or bulbasaur')
    target = COLUMNS[starter]
    commands = []
    waypoints = [{'zone': ZONE, 'x': START_X, 'y': ROW_Y}]
    x = START_X
    while x < target:
        commands.append('press right')
        commands.append('wait 8')
        x += 1
        waypoints.append({'zone': ZONE, 'x': x, 'y': ROW_Y})
    return {
        'schema': 1,
        'kind': 'journey-leg',
        'id': f'pallet-{starter}',
        'starter': starter,
        'seed': 42,
        'mode': 'acceptance',
        'prep_battle_cap': 0,
        'start': {'zone': ZONE, 'x': START_X, 'y': ROW_Y, 'facing': 'down'},
        'waypoints': waypoints,
        'commands': commands,
    }


def charmander_leg():
    return leg_for('charmander')


def squirtle_leg():
    return leg_for('squirtle')


def bulbasaur_leg():
    return leg_for('bulbasaur')


DRIVERS = {
    'charmander': charmander_leg,
    'squirtle': squirtle_leg,
    'bulbasaur': bulbasaur_leg,
}
