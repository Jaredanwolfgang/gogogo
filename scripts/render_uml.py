"""生成核心及第二阶段 UML 矢量类图；只依赖标准库。"""
from html import escape
from pathlib import Path


class Diagram:
    def __init__(self, height):
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="{height}" viewBox="0 0 1050 {height}">',
                      f'<rect width="1050" height="{height}" fill="white"/>',
                      '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto"><path d="M1,1 L9,5 L1,9" fill="none" stroke="#395e50" stroke-width="1.5"/></marker>',
                      '<marker id="triangle" markerWidth="12" markerHeight="12" refX="11" refY="6" orient="auto"><path d="M1,1 L11,6 L1,11 Z" fill="white" stroke="#395e50" stroke-width="1.5"/></marker>',
                      '<marker id="diamond" markerWidth="13" markerHeight="10" refX="1" refY="5" orient="auto"><path d="M1,5 L6,1 L11,5 L6,9 Z" fill="#395e50"/></marker></defs>']

    def box(self, x, y, name, lines, width=300):
        height = 48 + 29 * len(lines)
        self.parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="5" fill="#f0f6f2" stroke="#395e50" stroke-width="2"/>')
        self.parts.append(f'<line x1="{x}" y1="{y+39}" x2="{x+width}" y2="{y+39}" stroke="#395e50"/>')
        self.parts.append(f'<text x="{x+width/2}" y="{y+27}" text-anchor="middle" font-family="Helvetica,Arial" font-weight="bold" font-size="22">{escape(name)}</text>')
        for index, line in enumerate(lines):
            self.parts.append(f'<text x="{x+12}" y="{y+65+29*index}" font-family="Menlo,monospace" font-size="17">{escape(line)}</text>')

    def arrow(self, points, kind="arrow", composition=False):
        start = ' marker-start="url(#diamond)"' if composition else ''
        self.parts.append(f'<polyline points="{points}" fill="none" stroke="#395e50" stroke-width="2" marker-end="url(#{kind})"{start}/>')

    def save(self, name):
        self.parts.append('</svg>')
        (Path(__file__).resolve().parents[1] / 'docs' / name).write_text('\n'.join(self.parts))


def main():
    core = Diagram(820)
    core.box(25, 15, 'GuiClient', ['+ dispatch / refresh', '- client / tools'])
    core.box(375, 15, 'CommandController', ['+ execute / perform', '+ snapshot'])
    core.box(725, 15, 'ConsoleClient', ['+ run()', '- view: ConsoleView'])
    core.arrow('325,70 375,70')
    core.arrow('725,70 675,70', 'triangle')
    core.box(25, 205, 'JsonGameRepository', ['+ encode / decode', '+ save / load'])
    core.box(375, 205, 'GameService', ['+ new / play / ai_step', '+ start_replay / host_room'])
    core.box(725, 205, 'GameFactory', ['+ create / register', '- rules: RuleStrategy[]'])
    core.arrow('525,121 525,205')
    core.arrow('375,260 325,260')
    core.arrow('675,260 725,260')
    core.box(25, 400, 'GameState', ['board: Board (immutable)', 'turn / passes / outcome'])
    core.box(375, 400, 'GameSession', ['- history / events', '+ play / undo / resign'])
    core.box(725, 400, 'RuleStrategy (ABC)', ['+ initial_board / next_turn', '+ place / outcome'])
    core.arrow('525,311 525,400', composition=True)
    core.arrow('375,455 325,455', composition=True)
    core.arrow('675,455 725,455')
    core.arrow('875,311 875,400')
    core.box(25, 635, 'GomokuRules', ['+ place / outcome'])
    core.box(375, 635, 'GoRules', ['+ place / score / outcome'])
    core.box(725, 635, 'ReversiRules', ['+ flips / next_turn'])
    core.arrow('175,635 175,565 815,565 815,506', 'triangle')
    core.arrow('525,635 525,590 855,590 855,506', 'triangle')
    core.arrow('900,635 900,506', 'triangle')
    core.parts.append('<text x="25" y="790" font-family="Helvetica" font-size="18">Open triangle: inheritance   Filled diamond: composition   Arrow: association</text>')
    core.save('architecture.svg')

    extra = Diagram(760)
    extra.box(25, 15, 'AccountRepository', ['+ register / login / stats', '+ settle(game_id, ...)'])
    extra.box(375, 15, 'GameService', ['players: Participant[]', 'replay / connection'])
    extra.box(725, 15, 'Replay', ['frames / events / index', '+ seek / snapshot'])
    extra.arrow('375,70 325,70')
    extra.arrow('675,70 725,70', composition=True)
    extra.box(25, 220, 'LanHost', ['session: GameSession', '+ _execute / _publish'])
    extra.box(375, 220, 'LanConnection', ['+ call / close', 'updates: Queue'])
    extra.box(725, 220, 'MoveStrategy (ABC)', ['+ choose(session)'])
    extra.arrow('525,121 525,220')
    extra.arrow('375,270 325,270')
    extra.arrow('675,105 700,105 700,270 725,270')
    extra.box(725, 375, 'RandomAI', ['rng: Random', '+ choose(session)'])
    extra.arrow('875,375 875,297', 'triangle')
    extra.box(375, 530, 'HeuristicAI', ['+ choose(session)', 'uses ReversiPosition'])
    extra.arrow('675,575 875,575 875,481', 'triangle')
    extra.box(25, 530, 'MctsAI', ['+ choose / _rollout', '+ _minimax / _solve'])
    extra.arrow('325,575 375,575', 'triangle')
    extra.parts.append('<text x="25" y="710" font-family="Helvetica" font-size="18">TCP requests / responses connect LanConnection to the authoritative LanHost.</text>')
    extra.save('stage2-architecture.svg')


if __name__ == '__main__':
    main()
