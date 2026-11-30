# canvas-student 🎓

**A read-only Canvas LMS assistant for students, as a Claude Code skill.**
Ask *"what do I have due this week?"* or *"what do I need on the final to pass Algorithms?"* and get a straight answer from your own Canvas data.

[![tests](https://github.com/PedroGontijo13/canvas-student-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/PedroGontijo13/canvas-student-skill/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![deps](https://img.shields.io/badge/dependencies-none-brightgreen)
![license](https://img.shields.io/badge/license-MIT-green)

> 🇧🇷 [Leia em português](#-português)

## What it does

| You ask | It does |
| --- | --- |
| "How am I doing?" | Grades per course, explaining **current** vs **final** score (unsubmitted work counts as 0 in final) |
| "What's due?" | Upcoming deadlines in your time zone, plus overdue work and whether it's still open |
| "Will I pass X?" | **What-if**: the % you need on the remaining work to hit the pass mark, best and worst case, weighted groups supported |
| "Any news?" | Recent announcements from all courses, cleaned up |
| "Put it in my calendar" | Writes an `.ics` with every deadline and a 1-day reminder |
| "Help me study module 2" | Pulls the course pages and turns them into a summary + practice questions |

### Built to be safe
- **Read-only**: the script only sends `GET` requests. It can't submit, edit or delete anything.
- **Won't do your graded work**: the skill tells Claude not to answer open quizzes/exams; it helps you study instead.
- **Your token stays local**: saved in `~/.config/canvas-student/config.json` with `600` permissions, read with hidden input, never echoed.
- **Zero dependencies**: one Python file, standard library only. Read it in five minutes.

## Install

In Claude Code:
```text
/plugin marketplace add PedroGontijo13/canvas-student-skill
/plugin install canvas-student@canvas-student
```
Or copy the skill folder by hand:
```bash
git clone https://github.com/PedroGontijo13/canvas-student-skill
cp -r canvas-student-skill/skills/canvas-student ~/.claude/skills/
```

## Set up your Canvas token
1. In Canvas: **Account → Settings → Approved integrations → + New access token**.
2. In Claude Code, run (the `!` runs it in your shell, so the token never goes through the chat):
   ```text
   ! python3 ~/.claude/skills/canvas-student/scripts/canvas.py setup --base-url https://YOUR-SCHOOL.instructure.com
   ```
   (If you installed it as a plugin, just ask Claude *"set up canvas-student"* and it will give you the exact command.)
3. Ask away: *"what do I have due this week?"*

Some schools disable personal tokens for students. If **+ New access token** is missing, this won't work there.

## Try it without Canvas
Every command has a `--demo` mode with fake data:
```bash
python3 skills/canvas-student/scripts/canvas.py --demo upcoming
python3 skills/canvas-student/scripts/canvas.py --demo whatif Algorithms --target 60
```
```json
{
  "current_percent_on_graded": 59.83,
  "guaranteed_if_zero_on_rest": 24.57,
  "max_possible": 73.9,
  "target": 60.0,
  "needed_percent_on_remaining": 71.8,
  "verdict": "reachable",
  "notes": ["Retake/substitution rules ... are not modelled; ask your instructor.",
            "1 assignment(s) closed without submission were counted as 0."]
}
```

## CLI reference
```
canvas.py [--demo] setup | whoami | courses | grades [--course ID] | upcoming [--days N]
          | missing | announcements [--days N] | whatif COURSE [--target P]
          | calendar [--days N] [--out FILE] | study COURSE [--module TEXT]
```
All output is JSON. Config can also come from `CANVAS_BASE_URL` + `CANVAS_TOKEN` env vars.

## How "what-if" works
For each assignment group it splits points into *earned*, *graded* and *remaining*. Work you can no longer submit (lock date passed) counts as 0. It then solves for the single percentage `x` you'd need on every remaining item so the (weighted) final reaches the target. Drop-lowest rules and retakes aren't modelled, and the output says so.

## Contributing
Issues and PRs welcome, especially for school-specific quirks (grading schemes, letter grades, other LMS). Run the tests with:
```bash
python3 -m unittest discover -s tests -v
```

If this saved you from a missed deadline, a ⭐ helps other students find it.

---

## 🇧🇷 Português

**Assistente do Canvas (só leitura) para estudantes, como skill do Claude Code.** Pergunte *"o que tenho pra entregar essa semana?"* ou *"quanto preciso tirar na prova final pra passar?"* e receba a resposta a partir do seu próprio Canvas.

- **Notas** por disciplina, explicando a diferença entre nota *atual* e *final*
- **Prazos** no seu fuso, **pendências** atrasadas e se ainda dá pra entregar
- **Quanto preciso pra passar** (com pesos por grupo de atividades)
- **Avisos** recentes de todas as disciplinas
- **Agenda**: gera um `.ics` com todos os prazos e lembrete 1 dia antes
- **Estudo**: resumo do conteúdo dos módulos + questões de treino

**Seguro:** só faz leitura (`GET`), não responde prova/atividade avaliativa aberta e o token fica só no seu computador.

**Instalação** — no Claude Code:
```text
/plugin marketplace add PedroGontijo13/canvas-student-skill
/plugin install canvas-student@canvas-student
```
**Token** — no Canvas: *Conta → Configurações → Integrações aprovadas → + Novo token de acesso*. Depois rode no Claude Code:
```text
! python3 ~/.claude/skills/canvas-student/scripts/canvas.py setup --base-url https://SUA-FACULDADE.instructure.com
```
Sem Canvas? Use `--demo` em qualquer comando.

Se te salvou de perder um prazo, deixa uma ⭐ pra outros estudantes acharem.

## License
MIT © Pedro Gontijo
