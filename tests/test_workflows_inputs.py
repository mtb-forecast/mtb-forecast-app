"""Workflows: input booleano comparado com `false` precisa checar o evento — sem rede.

Nas execuções automáticas (schedule, workflow_run) os `inputs` vêm vazios, e na expressão do
GitHub Actions vazio == false é VERDADEIRO. Por isso `${{ inputs.instagram == false && '0' || '1' }}`
dava '0' em toda rodada automática: notícia climática, notícia externa e Reels nunca postaram
sozinhos no Instagram desde que foram criados (jul e set/2026); só os disparos manuais postavam.
Achado em 26/12/2026.

Rodar:  python -m unittest discover -s tests -v
"""

import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
COMPARA_FALSE = re.compile(r"inputs\.\w+\s*==\s*false")


class InputFalseComEvento(unittest.TestCase):
    def test_input_false_sempre_com_event_name(self):
        problemas = []
        for wf in sorted(WORKFLOWS.glob("*.yml")):
            for n, linha in enumerate(wf.read_text(encoding="utf-8").splitlines(), 1):
                if COMPARA_FALSE.search(linha) and "github.event_name" not in linha:
                    problemas.append(f"{wf.name}:{n}: {linha.strip()}")
        self.assertEqual(problemas, [], "input == false sem checar github.event_name:\n" + "\n".join(problemas))


if __name__ == "__main__":
    unittest.main()
