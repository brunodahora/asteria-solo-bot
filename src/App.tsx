import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties, Dispatch, ReactNode, SetStateAction } from 'react'
// Fontes empacotadas no build (funcionam offline). Latin cobre o pt-BR.
import '@fontsource/orbitron/latin-700.css'
import '@fontsource/rajdhani/latin-500.css'
import '@fontsource/rajdhani/latin-600.css'
import '@fontsource/rajdhani/latin-700.css'
import './App.css'

import logoUrl from './assets/logo.webp'
import manualSoloUrl from './assets/manual_solo_v2.pdf?url'

/* ==========================================================================
   DADOS DO JOGO — edite aqui
   ========================================================================== */

type Directive = 'EXTRAIR' | 'EXPANDIR' | 'EXPLORAR' | 'EXTERMINAR'

/** Cor do ícone de cada borda das cartas de Ação. */
const DIRECTIVE_COLOR: Record<Directive, { name: string; css: string }> = {
  EXTRAIR: { name: 'Azul', css: '#4d9fff' },
  EXPANDIR: { name: 'Verde', css: '#3ddc84' },
  EXPLORAR: { name: 'Roxo', css: '#b07cff' },
  EXTERMINAR: { name: 'Vermelho', css: '#ff4d4d' },
}

type AiCard = {
  id: number
  title: string
  /** Borda ativada nas cartas de Ação do Automa (Diretriz do turno). */
  directive: Directive
  /** Efeito Adicional da carta. Vazio quando não houver. */
  effect: string
  pressure: string
  /** Coluna "Exceções" do manual (seção 10). */
  exceptions?: string
  /** Pressão ignorada nestes níveis. */
  pressureSkipLevels?: string[]
  /** Pressão ignorada por estes Comandantes. */
  pressureSkipCommanders?: string[]
  /** Esclarecimento oficial do autor das regras (opcional). */
  note?: string
}

/** Baralho de IA — Manual Solo v2, seção 10. */
const AI_CARDS: AiCard[] = [
  {
    id: 1,
    title: 'Expansão Agressiva',
    directive: 'EXPANDIR',
    effect:
      'Se o Automa já tiver 3 Expandir na área (Lyra-9: 4), gira as novas cartas deste turno para Exterminar.',
    pressure: 'Se você estiver a 1 espaço de um Conflito, perde 1 recurso.',
  },
  {
    id: 2,
    title: 'Coleta Sistemática',
    directive: 'EXTRAIR',
    effect: 'O Automa ganha +1 Energia e +1 Minério (1 vez por turno).',
    pressure:
      'Se você tiver 2 ou mais cartas de Planeta na mão, descarte 1 delas (a de menor Força; empate: você escolhe).',
    exceptions: 'Vale em todos os níveis.',
  },
  {
    id: 3,
    title: 'Sondagem Orbital',
    directive: 'EXPLORAR',
    effect:
      'Abre 1 Planeta além das cartas reveladas (ou manda 1 do Baralho de Planetas para a Reserva do Automa, se já houver 3 abertos).',
    pressure:
      'Se você tiver 2 ou mais cartas de Planeta na mão, o Automa toma 1 delas (a de menor Força; empate: você escolhe) para a Reserva de Planetas dele.',
    exceptions: 'Pressão não vale no Iniciante.',
    pressureSkipLevels: ['iniciante'],
    note: 'Bordas Explorar nos planetas não abrem planeta: valem apenas pela cor e pela Força.',
  },
  {
    id: 4,
    title: 'Cerco de Combate',
    directive: 'EXTERMINAR',
    effect: '+1 de Força para o Automa no Planeta Prioritário até o próximo Conflito ali.',
    pressure: 'Você descarta 1 carta de Ação OU perde 2 recursos.',
    note: 'Vale só no Planeta Prioritário, mesmo que o Automa espelhe em vários planetas.',
  },
  {
    id: 5,
    title: 'Manobra de Engenharia',
    directive: 'EXPANDIR',
    effect: '',
    pressure: 'O Automa ganha +1 de Força em todos os Conflitos neste turno.',
  },
  {
    id: 6,
    title: 'Invasão em Massa',
    directive: 'EXTERMINAR',
    effect:
      'Se for o 1º marcador no planeta alvo (o Planeta Prioritário), o Automa avança 2 espaços no lugar do avanço normal.',
    pressure: 'Você perde 1 Minério se tiver 3+ na trilha.',
    note: '2 espaços no total, nunca 3.',
  },
  {
    id: 7,
    title: 'Exploração Profunda',
    directive: 'EXPLORAR',
    effect: '',
    pressure:
      'Se você tiver 2 ou mais cartas de Planeta na mão, o Automa toma 1 delas (a de menor Força; empate: você escolhe) para a Reserva de Planetas dele.',
    exceptions: 'Pressão não vale no Iniciante. Valerius Vex ignora esta Pressão.',
    pressureSkipLevels: ['iniciante'],
    pressureSkipCommanders: ['belico'],
  },
  {
    id: 8,
    title: 'Mobilização Total',
    directive: 'EXTRAIR',
    effect: 'O Automa ganha +2 no recurso mais baixo e +1 no mais alto (1 vez por turno).',
    pressure:
      'Se você tiver 2 ou mais cartas de Planeta na mão, o Automa toma 1 delas (a de menor Força; empate: você escolhe) para a Reserva de Planetas dele.',
    exceptions: 'Pressão não vale no Iniciante.',
    pressureSkipLevels: ['iniciante'],
  },
]

type Commander = {
  id: string
  name: string
  archetype: string
  focus: string
  focusDetail?: string
  passiveRule: string
  /** Prioridade de Planeta (seção 9), igual ao manual. */
  priority: string
  /** Quando a regra do Comandante substitui a Diretriz de cor da carta de IA. */
  directiveOverride?: string
  /**
   * Conversão de Diretriz. `rule` é o texto do manual; `text` é o lembrete
   * mostrado na carta; `on` limita a uma Diretriz específica.
   */
  conversion?: { on?: Directive; rule: string; text: string }
  /** Bônus de Força em Conflitos da passiva (sem `condition` = sempre). */
  conflictBonus?: { amount: number; condition?: string }
}

/**
 * Comandantes e Modo Genérico — Manual Solo v2, seção 9.
 * O primeiro da lista é o padrão.
 */
const COMMANDERS: Commander[] = [
  {
    id: 'generico',
    name: 'Modo Genérico',
    archetype: 'Sem Comandante',
    focus: 'Sem foco especial',
    passiveRule:
      '+3 de Força em Conflitos em todos os níveis (faz o papel da passiva de Comandante; soma-se ao +1 do Veterano e do Impossível).',
    priority: 'Planeta aberto onde você está mais avançado (empate: mais à esquerda).',
    conflictBonus: { amount: 3 },
  },
  {
    id: 'belico',
    name: 'Valerius Vex',
    archetype: 'Bélico',
    focus: 'Vitória Militar',
    focusDetail: 'Domina 3 planetas',
    passiveRule:
      'Sem bônus fixo por Exterminar. Sempre que virar carta do Baralho de Ação, escolhe a borda com o maior valor de Força (substitui a Diretriz; desempate: Exterminar → Expandir → Explorar → Extrair). Vex ignora a Pressão da Carta de IA 07.',
    priority: 'Planeta aberto mais próximo de Conflito (empate: mais à esquerda).',
    directiveOverride:
      'Valerius Vex: em cada carta de Ação revelada, use a borda de maior Força (desempate: Exterminar → Expandir → Explorar → Extrair). O Efeito Adicional e a Pressão da Carta de IA continuam valendo (exceto a Pressão da 07).',
  },
  {
    id: 'cartografo',
    name: 'Kairos Solis',
    archetype: 'Cartógrafo',
    focus: 'Vitória de Exploração',
    focusDetail: '3 abertos + 2 na Reserva',
    passiveRule:
      'Começa com 1 Planeta na Reserva. Com 3 planetas abertos e Diretriz Explorar, ganha 1 planeta na Reserva. Com 2+ na Reserva: +1 de Força em Conflitos. Conquista a Vitória de Exploração com 2 planetas na Reserva (em vez de 3).',
    priority: 'Planeta sem marcador ou com menos cartas.',
    conversion: {
      on: 'EXTERMINAR',
      rule: 'Se a Diretriz for Exterminar e o Planeta Prioritário estiver vazio (sem marcador de nenhum dos dois): converte em Explorar.',
      text: 'Kairos Solis: se o Planeta Prioritário estiver vazio (sem marcador de nenhum dos dois), a Diretriz vira Explorar.',
    },
    conflictBonus: { amount: 1, condition: 'com 2+ na Reserva' },
  },
  {
    id: 'engenheira',
    name: 'Lyra-9',
    archetype: 'Engenheira',
    focus: 'Vitória Tecnológica',
    focusDetail: '4 Expandir na área + 1 por Planeta',
    passiveRule:
      'Mantém até 4 cartas Expandir na área e precisa de 4 para a Vitória Tecnológica. Com 2+ Expandir na área: +1 de Força no total em Conflitos.',
    priority: 'Planeta sem carta Expandir do Automa.',
    conversion: {
      on: 'EXTRAIR',
      rule: 'Se a Diretriz for Extrair e Lyra-9 não tiver nenhuma carta Expandir na área: converte em Expandir.',
      text: 'Lyra-9: se não tiver nenhuma carta Expandir na área, a Diretriz vira Expandir.',
    },
    conflictBonus: { amount: 1, condition: 'com 2+ Expandir na área' },
  },
  {
    id: 'magnata',
    name: 'Magnus Vantage',
    archetype: 'Magnata',
    focus: 'Vitória Econômica',
    focusDetail: '9 Energia / 9 Minério',
    passiveRule:
      'Começa em 4/4. Ao Extrair (Diretriz ou Coleta), ganha +1 extra no recurso mais baixo. Com 6+ recursos somados: +3 de Força em Conflitos.',
    priority: 'Planeta com maior valor de recursos.',
    conversion: {
      rule: 'Se não puder cumprir uma ação, converte em Extrair (+2 no menor recurso, +1 no maior).',
      text: 'Magnus Vantage: se não puder cumprir uma ação, a Diretriz vira Extrair (+2 no menor recurso, +1 no maior).',
    },
    conflictBonus: { amount: 3, condition: 'com 6+ recursos somados' },
  },
]

type Difficulty = {
  id: string
  name: string
  level: 1 | 2 | 3 | 4
  /** Rótulo do manual: Fácil, Normal, Difícil, Expert. */
  label: string
  /** Resumo do nível (modal e painel lateral). */
  description: string
  /** Colunas da tabela da seção 8 do manual. */
  table: { cards: string; bonus: string; extra: string }
  /** Quantas cartas de IA o Automa revela no turno `turn` (1, 2, 3...). */
  cardsPerTurn: (turn: number) => 1 | 2
  /** Bônus fixo de Força do nível em Conflitos. */
  levelBonus?: number
  /** Ajuste extra na preparação da partida. */
  setupNote?: string
  /** Lembrete para o turno 1 (ex.: quando o Automa joga primeiro). */
  firstTurnNote?: string
  /** O Automa joga antes do jogador (Impossível). */
  automaFirst?: boolean
}

/** Níveis de dificuldade — Manual Solo v2, seção 8. */
const DIFFICULTIES: Difficulty[] = [
  {
    id: 'iniciante',
    name: 'Iniciante',
    label: 'Fácil',
    level: 1,
    description:
      '1 carta de IA por turno. Sem bônus base de Força (as passivas dos Comandantes e o +3 do Modo Genérico continuam valendo). Ignore as Pressões marcadas "não vale no Iniciante" (Cartas de IA 03, 07 e 08).',
    table: {
      cards: '1',
      bonus:
        'Nenhum bônus base. As passivas dos Comandantes e o +3 do Modo Genérico continuam valendo.',
      extra: 'Ignore as Pressões marcadas "não vale no Iniciante" (Cartas de IA 03, 07 e 08).',
    },
    cardsPerTurn: () => 1,
  },
  {
    id: 'padrao',
    name: 'Padrão',
    label: 'Normal',
    level: 2,
    description: '1 carta de IA por turno. Nenhum bônus base de Força.',
    table: { cards: '1', bonus: 'Nenhum bônus base.', extra: '—' },
    cardsPerTurn: () => 1,
  },
  {
    id: 'veterano',
    name: 'Veterano',
    label: 'Difícil',
    level: 3,
    description:
      '2 cartas de IA em turnos pares (a 1ª faz o espelhamento, a 2ª age no Planeta Prioritário) + 1 de Força fixa em Conflitos para todos.',
    table: {
      cards: '2 nos turnos pares (1ª espelha, 2ª age no Planeta Prioritário)',
      bonus: '+1 fixo para todos',
      extra: '—',
    },
    cardsPerTurn: (turn) => (turn % 2 === 0 ? 2 : 1),
    levelBonus: 1,
  },
  {
    id: 'impossivel',
    name: 'Impossível',
    label: 'Expert',
    level: 4,
    description:
      '2 cartas de IA em todos os turnos, inicia com marcador no 1º espaço do planeta mais à esquerda e +1 de Força fixa em Conflitos para todos. O Automa sempre joga primeiro; no Turno 1, a 1ª carta atua no planeta mais à esquerda e a 2ª no 2º planeta aberto.',
    table: {
      cards: '2 em todos os turnos',
      bonus: '+1 fixo para todos',
      extra:
        'O Automa começa com marcador no 1º espaço do planeta mais à esquerda e sempre joga primeiro (Turno 1: seção 4).',
    },
    cardsPerTurn: () => 2,
    levelBonus: 1,
    setupNote: 'Coloque um marcador do Automa no 1º espaço do planeta mais à esquerda.',
    automaFirst: true,
    firstTurnNote:
      'O Automa joga primeiro. No turno 1 não há o que espelhar: a 1ª carta atua no planeta mais à esquerda e a 2ª no 2º planeta aberto.',
  },
]

const DEFAULT_DIFFICULTY_ID = 'padrao'

/** Ajustes de preparação de cada Comandante (além da Regra Passiva). */
const COMMANDER_SETUP: Record<string, string> = {
  cartografo: 'Kairos Solis: coloque 1 carta do topo do Baralho de Planetas na Reserva de Planetas.',
  magnata: 'Magnus Vantage: a Carta de Recursos do Automa começa em 4/4.',
}

/** Por que a Pressão desta carta não vale nesta partida (ou undefined se vale). */
function pressureSkipReason(card: AiCard, commander: Commander, difficulty: Difficulty) {
  if (card.pressureSkipCommanders?.includes(commander.id)) {
    return `${commander.name} ignora esta Pressão.`
  }
  if (card.pressureSkipLevels?.includes(difficulty.id)) {
    return `Não vale no ${difficulty.name}.`
  }
  return undefined
}

/** Resumo do bônus de Força do Automa em Conflitos (Comandante + nível). */
function conflictBonusText(commander: Commander, difficulty: Difficulty) {
  const cb = commander.conflictBonus
  const lb = difficulty.levelBonus
  const parts: string[] = []
  if (cb) parts.push(`${commander.name} +${cb.amount}${cb.condition ? ` ${cb.condition}` : ''}`)
  if (lb) parts.push(`nível +${lb}`)
  if (parts.length === 0) return undefined
  const total = cb && !cb.condition && lb ? ` = +${cb.amount + lb}` : ''
  return `${parts.join(', ')}${total}.`
}

const LINKS = {
  github: 'https://github.com/brunodahora/asteria-solo-bot',
  /** Cole aqui o link da página do jogo no BoardGameGeek. */
  boardGameGeek: '',
}

const APP_VERSION = '3.0.0'

/* ==========================================================================
   Estado e utilidades
   ========================================================================== */

const STORAGE_KEY = 'asteria-solo-bot:v3'

type Tab = 'jogo' | 'regras' | 'creditos'
const TABS: Tab[] = ['jogo', 'regras', 'creditos']

type TurnRecord = {
  /** Número do turno do Automa (1, 2, 3...). */
  turn: number
  /** Cartas de IA reveladas neste turno, em ordem. */
  cards: number[]
  /** O baralho de IA acabou e foi reembaralhado neste turno. */
  reshuffled: boolean
}

type GameState = {
  commanderId: string
  difficultyId: string
  /** Ids das cartas que ainda estão no baralho de IA, na ordem de compra. */
  deck: number[]
  /** Turnos jogados, do mais antigo ao mais recente. */
  turns: TurnRecord[]
  /** Quantas vezes o baralho de IA foi formado (1 = baralho inicial). */
  cycle: number
  configured: boolean
}

const cardById = new Map(AI_CARDS.map((c) => [c.id, c]))
const ALL_IDS = AI_CARDS.map((c) => c.id)

function randomInt(max: number) {
  if (globalThis.crypto?.getRandomValues) {
    const buf = new Uint32Array(1)
    globalThis.crypto.getRandomValues(buf)
    return buf[0] % max
  }
  return Math.floor(Math.random() * max)
}

function shuffled(ids: number[]) {
  const out = [...ids]
  for (let i = out.length - 1; i > 0; i--) {
    const j = randomInt(i + 1)
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

function freshState(): GameState {
  return {
    commanderId: COMMANDERS[0].id,
    difficultyId: DEFAULT_DIFFICULTY_ID,
    deck: shuffled(ALL_IDS),
    turns: [],
    cycle: 1,
    configured: false,
  }
}

/**
 * Joga um turno do Automa: revela 1 ou 2 cartas (conforme a dificuldade).
 * Se o baralho acabar no meio do turno, embaralha as cartas usadas, menos as
 * que já estão em jogo neste turno. Se acabar no fim do turno, embaralha
 * todas (Fase 3 — Manutenção).
 */
function playTurn(g: GameState, difficulty: Difficulty): GameState {
  const turn = (g.turns.at(-1)?.turn ?? 0) + 1
  const count = difficulty.cardsPerTurn(turn)
  let deck = [...g.deck]
  let cycle = g.cycle
  let reshuffled = false
  const cards: number[] = []
  for (let i = 0; i < count; i++) {
    if (deck.length === 0) {
      deck = shuffled(ALL_IDS.filter((id) => !cards.includes(id)))
      cycle++
      reshuffled = true
    }
    cards.push(deck.shift()!)
  }
  if (deck.length === 0) {
    deck = shuffled(ALL_IDS)
    cycle++
    reshuffled = true
  }
  return { ...g, deck, cycle, turns: [...g.turns, { turn, cards, reshuffled }] }
}

const isIdList = (v: unknown): v is number[] =>
  Array.isArray(v) && v.every((id) => typeof id === 'number' && cardById.has(id))

/** Carrega o estado salvo; descarta se estiver inválido ou se as cartas mudaram. */
function loadState(): GameState {
  try {
    // Saves de versões anteriores guardam regras antigas: descarte-os.
    for (const old of ['asteria-solo-bot:v1', 'asteria-solo-bot:v2']) localStorage.removeItem(old)
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return freshState()
    const s = JSON.parse(raw) as Partial<GameState>
    const validDeck = isIdList(s.deck) && new Set(s.deck).size === s.deck.length
    const validTurns =
      Array.isArray(s.turns) &&
      s.turns.every(
        (t) =>
          t &&
          Number.isInteger(t.turn) &&
          isIdList(t.cards) &&
          t.cards.length > 0 &&
          t.cards.length <= 2,
      )
    if (!validDeck || !validTurns || s.deck!.length === 0) return freshState()
    return {
      commanderId: COMMANDERS.some((c) => c.id === s.commanderId)
        ? s.commanderId!
        : COMMANDERS[0].id,
      difficultyId: DIFFICULTIES.some((d) => d.id === s.difficultyId)
        ? s.difficultyId!
        : DEFAULT_DIFFICULTY_ID,
      deck: s.deck!,
      turns: s.turns!.map((t) => ({ ...t, reshuffled: t.reshuffled === true })),
      cycle: Number.isInteger(s.cycle) && s.cycle! > 0 ? s.cycle! : 1,
      configured: s.configured === true,
    }
  } catch {
    return freshState()
  }
}

function tabFromHash(): Tab {
  const h = window.location.hash.replace('#', '')
  return (TABS as string[]).includes(h) ? (h as Tab) : 'jogo'
}

const pad = (n: number) => String(n).padStart(2, '0')

/**
 * Como o jogador chegou ao foco atual. Depois de um clique, Espaço/Enter
 * continuam comprando carta em vez de reativar o último botão clicado.
 */
let lastNavigation: 'pointer' | 'keyboard' = 'pointer'
if (typeof window !== 'undefined') {
  window.addEventListener('pointerdown', () => (lastNavigation = 'pointer'), true)
  window.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'Tab' || e.key.startsWith('Arrow')) lastNavigation = 'keyboard'
    },
    true,
  )
}

/* ==========================================================================
   Ícones
   ========================================================================== */

function AsteriaMark({ className }: { className?: string }) {
  return <img className={className} src={logoUrl} alt="" aria-hidden="true" />
}

const icon = (d: ReactNode) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
    {d}
  </svg>
)

const Icons = {
  play: icon(<path d="M4 4h16v16H4zM9 8l7 4-7 4z" />),
  rules: icon(<path d="M5 3h11l3 3v15H5zM9 9h6M9 13h6M9 17h4" />),
  credits: icon(<path d="M12 3 4 7v6c0 4 3.5 7 8 8 4.5-1 8-4 8-8V7zM9 12l2 2 4-4" />),
  draw: icon(<path d="M7 3h10v14H7zM12 21v-4M9 19l3 3 3-3" />),
  shuffle: icon(<path d="M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5" />),
  gear: icon(
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" />
    </>,
  ),
  close: icon(<path d="M5 5l14 14M19 5 5 19" />),
  chevron: icon(<path d="M6 9l6 6 6-6" />),
  github: icon(
    <path d="M9 19c-4 1.5-4-2-6-2.5m12 5v-3.5a3 3 0 0 0-1-2.4c3-.3 6-1.5 6-6.6a5 5 0 0 0-1.4-3.6 4.7 4.7 0 0 0-.1-3.5s-1.1-.4-3.6 1.3a12.3 12.3 0 0 0-6.4 0C6.1 1.4 5 1.8 5 1.8a4.7 4.7 0 0 0-.1 3.5A5 5 0 0 0 3.5 9c0 5 3 6.3 6 6.6a3 3 0 0 0-1 2.4V22" />,
  ),
  dice: icon(
    <>
      <path d="M4 4h16v16H4z" />
      <circle cx="9" cy="9" r="1" fill="currentColor" />
      <circle cx="15" cy="15" r="1" fill="currentColor" />
      <circle cx="15" cy="9" r="1" fill="currentColor" />
      <circle cx="9" cy="15" r="1" fill="currentColor" />
    </>,
  ),
}

/* ==========================================================================
   App
   ========================================================================== */

export default function App() {
  const [tab, setTab] = useState<Tab>(tabFromHash)
  const [game, setGame] = useState<GameState>(loadState)
  const [setupOpen, setSetupOpen] = useState(() => !game.configured)

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(game))
    } catch {
      /* armazenamento indisponível (ex.: modo privado) — segue sem salvar */
    }
  }, [game])

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const goTo = (t: Tab) => {
    setTab(t)
    if (window.location.hash !== `#${t}`) {
      history.replaceState(null, '', `#${t}`)
    }
    window.scrollTo({ top: 0 })
  }

  const commander = COMMANDERS.find((c) => c.id === game.commanderId) ?? COMMANDERS[0]
  const difficulty =
    DIFFICULTIES.find((d) => d.id === game.difficultyId) ?? DIFFICULTIES[0]

  return (
    <div className="app">
      <header className="topbar" inert={setupOpen}>
        <div className="brand">
          <AsteriaMark className="brand__mark" />
          <div>
            <h1 className="brand__title">Protocolo Asteria</h1>
            <div className="brand__sub">Companheiro Solo</div>
          </div>
        </div>
        <nav className="nav" aria-label="Navegação principal">
          <NavButton tab="jogo" current={tab} onSelect={goTo} icon={Icons.play}>
            Jogo
          </NavButton>
          <NavButton tab="regras" current={tab} onSelect={goTo} icon={Icons.rules}>
            Regras do Bot
          </NavButton>
          <NavButton tab="creditos" current={tab} onSelect={goTo} icon={Icons.credits}>
            Créditos
          </NavButton>
        </nav>
      </header>

      <main className="main" inert={setupOpen}>
        {tab === 'jogo' && (
          <GamePage
            game={game}
            setGame={setGame}
            commander={commander}
            difficulty={difficulty}
            onOpenSetup={() => setSetupOpen(true)}
            shortcutsEnabled={!setupOpen}
          />
        )}
        {tab === 'regras' && <RulesPage />}
        {tab === 'creditos' && <CreditsPage />}
      </main>

      {setupOpen && (
        <SetupModal
          initialCommanderId={game.commanderId}
          initialDifficultyId={game.difficultyId}
          canCancel={game.configured}
          onCancel={() => setSetupOpen(false)}
          onConfirm={(commanderId, difficultyId, restart) => {
            setGame((g) =>
              restart || !g.configured
                ? { ...freshState(), commanderId, difficultyId, configured: true }
                : { ...g, commanderId, difficultyId },
            )
            setSetupOpen(false)
            goTo('jogo')
          }}
        />
      )}
    </div>
  )
}

function NavButton({
  tab,
  current,
  onSelect,
  icon,
  children,
}: {
  tab: Tab
  current: Tab
  onSelect: (t: Tab) => void
  icon: ReactNode
  children: ReactNode
}) {
  return (
    <button
      type="button"
      className="nav__btn"
      aria-current={tab === current ? 'page' : undefined}
      onClick={() => onSelect(tab)}
    >
      {icon}
      <span>{children}</span>
    </button>
  )
}

/* ==========================================================================
   Página: Jogo
   ========================================================================== */

function GamePage({
  game,
  setGame,
  commander,
  difficulty,
  onOpenSetup,
  shortcutsEnabled,
}: {
  game: GameState
  setGame: Dispatch<SetStateAction<GameState>>
  commander: Commander
  difficulty: Difficulty
  onOpenSetup: () => void
  shortcutsEnabled: boolean
}) {
  /** Índice em `turns` sendo exibido; null = o turno mais recente. */
  const [viewIndex, setViewIndex] = useState<number | null>(null)
  const [animKey, setAnimKey] = useState(0)

  const total = AI_CARDS.length
  const remaining = game.deck.length
  const lastIdx = game.turns.length - 1
  const shownIdx = viewIndex !== null && viewIndex <= lastIdx ? viewIndex : lastIdx
  const shown = shownIdx >= 0 ? game.turns[shownIdx] : undefined
  const isLatest = shownIdx === lastIdx
  const nextTurn = (game.turns.at(-1)?.turn ?? 0) + 1
  const nextCount = difficulty.cardsPerTurn(nextTurn)
  const drawLabel = nextCount === 2 ? 'Próximas 2 Cartas' : 'Próxima Carta'

  const draw = useCallback(() => {
    setGame((g) => playTurn(g, difficulty))
    setViewIndex(null)
    setAnimKey((k) => k + 1)
  }, [difficulty, setGame])

  const reshuffle = useCallback(() => {
    if (
      game.deck.length < AI_CARDS.length &&
      !window.confirm(
        'Reiniciar o baralho de IA? Todas as cartas voltam ao baralho e ele é embaralhado de novo. O histórico de turnos é mantido.',
      )
    ) {
      return
    }
    setGame((g) => ({ ...g, deck: shuffled(ALL_IDS), cycle: g.cycle + 1 }))
  }, [game.deck.length, setGame])

  // Se o botão focado sumir após revelar, o foco volta para o botão de compra
  // em vez de cair no <body>.
  const drawBtnRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (animKey === 0) return
    const el = document.activeElement
    if (el && el !== document.body) return
    if (document.querySelector('.modal')) return
    drawBtnRef.current?.focus({ preventScroll: true })
  }, [animKey])

  // Atalho: Espaço ou Enter joga o turno do Automa. Fica de fora quando o
  // jogador navega pelo teclado num controle, que recebe a tecla normalmente.
  useEffect(() => {
    if (!shortcutsEnabled) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== ' ' && e.key !== 'Enter') return
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return
      const el = document.activeElement
      if (el && el !== document.body) {
        if (el.matches('input, textarea, select, [contenteditable]')) return
        // Navegando por Tab: a tecla ativa o controle focado, como de costume.
        if (lastNavigation === 'keyboard') return
      }
      e.preventDefault()
      draw()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [draw, shortcutsEnabled])

  const announce =
    shown && isLatest
      ? `Turno ${shown.turn}: ${shown.cards
          .map((id) => `carta ${pad(id)}, ${cardById.get(id)!.title}`)
          .join(' e ')}.`
      : ''

  const setupNotes = [
    COMMANDER_SETUP[commander.id],
    difficulty.setupNote,
  ].filter((n): n is string => Boolean(n))

  return (
    <section className="page" aria-labelledby="game-title">
      <div className="page-head">
        <div>
          <span className="eyebrow">
            Turno {game.turns.at(-1)?.turn ?? 0} · Baralho {game.cycle}
          </span>
          <h2 id="game-title">Painel do Automa</h2>
        </div>
        <div className="glow">
          <div className="hud mission-badge" role="group" aria-label="Missão ativa">
            <div className="mission-badge__item">
              <span className="mission-badge__label">Comandante</span>
              <span className="mission-badge__value">{commander.name}</span>
            </div>
            <span className="mission-badge__sep" />
            <div className="mission-badge__item">
              <span className="mission-badge__label">Nível</span>
              <span className="mission-badge__value">
                {difficulty.name}
                <DifficultyDots level={difficulty.level} />
              </span>
            </div>
            <button type="button" className="btn btn--ghost btn--sm" onClick={onOpenSetup}>
              {Icons.gear}
              Configurar
            </button>
          </div>
        </div>
      </div>

      <div className="play-grid">
        <div>
          <div className="hud deck-bar">
            <div className="counter">
              <span className="counter__text">
                Cartas restantes: <strong>{remaining}</strong>/{total}
              </span>
              <div className="pips" aria-hidden="true">
                {Array.from({ length: total }, (_, i) => (
                  <i key={i} className={i < total - remaining ? 'used' : undefined} />
                ))}
              </div>
            </div>
            <div className="deck-actions">
              <button ref={drawBtnRef} type="button" className="btn btn--xl" onClick={draw}>
                {Icons.draw}
                {drawLabel}
              </button>
              <button type="button" className="btn btn--danger" onClick={reshuffle}>
                {Icons.shuffle}
                Embaralhar / Reiniciar
              </button>
            </div>
          </div>

          <p className="sr-only" aria-live="polite">
            {announce}
          </p>

          <div className="stage">
            {shown ? (
              <div key={`${animKey}-${shownIdx}`} className="card-wrap is-entering">
                <TurnPhases difficulty={difficulty} commander={commander} />
                {!(shown.turn === 1 && difficulty.automaFirst) && (
                  <PriorityNote commander={commander} />
                )}
                {shown.cards.length === 2 && !(shown.turn === 1 && difficulty.automaFirst) && (
                  <p className="turn-note">
                    <b>2 cartas de IA neste turno.</b> Resolva em sequência. A 1ª faz o
                    espelhamento completo; a 2ª revela 1 carta de Ação só no Planeta Prioritário.
                    Cada carta aplica seu efeito adicional e sua Pressão.
                  </p>
                )}
                {shown.turn === 1 && difficulty.firstTurnNote && (
                  <p className="turn-note">{difficulty.firstTurnNote}</p>
                )}
                <div className="turn-cards">
                  {shown.cards.map((id, i) => {
                    const card = cardById.get(id)!
                    return (
                      <CardView
                        key={id}
                        card={card}
                        total={total}
                        turn={shown.turn}
                        position={shown.cards.length === 2 ? i + 1 : undefined}
                        isLatest={isLatest}
                        commander={commander}
                        difficulty={difficulty}
                        opening={shown.turn === 1 && !!difficulty.automaFirst}
                      />
                    )
                  })}
                </div>
                {shown.reshuffled && (
                  <p className="turn-note turn-note--alert">
                    O baralho de IA acabou neste turno e foi reembaralhado (Fase 3 — Manutenção).
                  </p>
                )}
              </div>
            ) : (
              <EmptyStage
                onDraw={draw}
                drawLabel={drawLabel}
                commander={commander}
                setupNotes={setupNotes}
                automaFirst={!!difficulty.automaFirst}
              />
            )}
          </div>
        </div>

        <aside className="side">
          <div className="hud side-panel">
            <h3>
              Histórico
              <small>
                {game.turns.length} {game.turns.length === 1 ? 'turno' : 'turnos'}
              </small>
            </h3>
            {game.turns.length === 0 ? (
              <p className="muted">Nenhum turno do Automa ainda.</p>
            ) : (
              <ol className="history" reversed>
                {game.turns
                  .map((t, i) => ({ t, i }))
                  .reverse()
                  .map(({ t, i }) => (
                    <li key={t.turn}>
                      <button
                        type="button"
                        aria-current={i === shownIdx ? 'true' : undefined}
                        onClick={() => {
                          setViewIndex(i === lastIdx ? null : i)
                          setAnimKey((k) => k + 1)
                        }}
                      >
                        <span className="history__turn">T{t.turn}</span>
                        <span className="history__cards">
                          {t.cards.map((id) => (
                            <span key={id} className="history__card">
                              <span className="history__num">{pad(id)}</span>
                              <span className="history__title">{cardById.get(id)!.title}</span>
                            </span>
                          ))}
                        </span>
                        {t.reshuffled && (
                          <span className="history__flag" title="Baralho reembaralhado">
                            {Icons.shuffle}
                          </span>
                        )}
                      </button>
                    </li>
                  ))}
              </ol>
            )}
          </div>

          <div className="hud side-panel">
            <h3>
              Nível
              <small>{difficulty.name}</small>
            </h3>
            <p className="muted">{difficulty.description}</p>
          </div>

          <div className="hud side-panel">
            <h3>
              Comandante
              <small>{commander.archetype}</small>
            </h3>
            <CommanderSummary commander={commander} />
          </div>
        </aside>
      </div>
    </section>
  )
}

function DifficultyDots({ level }: { level: number }) {
  return (
    <span className="diff-dots" role="img" aria-label={`Nível ${level} de 4`}>
      {[1, 2, 3, 4].map((n) => (
        <i key={n} className={n <= level ? 'on' : undefined} />
      ))}
    </span>
  )
}

/** Resumo das 3 fases do turno do Automa (Manual Solo v2, seção 3). */
function TurnPhases({ difficulty, commander }: { difficulty: Difficulty; commander: Commander }) {
  const bonus = conflictBonusText(commander, difficulty)
  return (
    <ol className="phases" aria-label="Fases do turno do Automa">
      <li className="hud phase">
        <b>Fase 1 · Coleta</b>
        +1 recurso (o menor na trilha) por borda Extrair (Azul) dele em jogo nos planetas e por
        Expandir (Verde) na área de jogo do Automa.
      </li>
      <li className="hud phase phase--active">
        <b>Fase 2 · Diretriz e Espelho</b>
        1º Diretriz e efeito adicional. 2º Espelho: 1 carta de Ação em cada planeta aberto onde
        você baixou carta de Ação (ou no Planeta Prioritário, se você não baixou nenhuma), avançando 1 em cada.
        3º Pressão.
      </li>
      <li className="hud phase">
        <b>Fase 3 · Conflito</b>
        Marcadores no mesmo espaço: resolva o Conflito (Militar: na hora). Depois dele, as Expandir do
        Automa naquele planeta vão para a área dele (limite 3, ou 4 para Lyra-9); o resto, ao descarte. Baralho de Ação ou de IA vazio: embaralhe os
        descartes. Verifique as vitórias não militares.
        {bonus && <em> Força em Conflitos: {bonus}</em>}
      </li>
    </ol>
  )
}

/** Planeta Prioritário do Comandante (Manual Solo v2, seções 4 e 9), lembrado a cada turno. */
function PriorityNote({ commander }: { commander: Commander }) {
  return (
    <p className="turn-note">
      <b>Planeta Prioritário:</b>{' '}
      {commander.priority.replace(/ \(empate:.*\)\./, '.')}{' '}
      Empate: o planeta aberto mais à esquerda.
    </p>
  )
}

function DirectiveTag({ directive }: { directive: Directive }) {
  const color = DIRECTIVE_COLOR[directive]
  return (
    <span className="directive" style={{ '--dir': color.css } as CSSProperties}>
      <i aria-hidden="true" />
      {directive}
      <small>Borda {color.name}</small>
    </span>
  )
}

function CardView({
  card,
  total,
  turn,
  position,
  isLatest,
  commander,
  difficulty,
  opening = false,
}: {
  card: AiCard
  total: number
  turn: number
  /** 1 ou 2 quando o turno revela 2 cartas. */
  position?: number
  isLatest: boolean
  commander: Commander
  difficulty: Difficulty
  /** Turno 1 do Impossível: o Automa joga primeiro e não há o que espelhar. */
  opening?: boolean
}) {
  const conversion =
    commander.conversion && (!commander.conversion.on || commander.conversion.on === card.directive)
      ? commander.conversion.text
      : undefined
  const skip = pressureSkipReason(card, commander, difficulty)
  const role = opening
    ? position === 2
      ? '2ª carta · 2º planeta aberto'
      : '1ª carta · planeta mais à esquerda'
    : position === 1
      ? '1ª carta · espelhamento completo'
      : position === 2
        ? '2ª carta · só no Planeta Prioritário'
        : 'Protocolo Asteria · Ação Espelho'
  return (
    <div className="glow--red">
      <article className="hud ai-card" aria-label={`Carta de IA ${pad(card.id)}`}>
        <header className="hud ai-card__head">
          <div className="hud ai-card__num">{pad(card.id)}</div>
          <div>
            <h3 className="ai-card__title">{card.title}</h3>
            <div className="ai-card__sub">
              Carta de IA {pad(card.id)}/{pad(total)}
            </div>
          </div>
        </header>

        <section
          className="hud ai-section ai-section--directive"
          style={{ '--dir': DIRECTIVE_COLOR[card.directive].css } as CSSProperties}
        >
          <div className="ai-section__label">
            <span className="step">1</span>Diretriz e Efeito Adicional
          </div>
          <p className="ai-section__text">
            <DirectiveTag directive={card.directive} />
          </p>
          {commander.directiveOverride && (
            <p className="ai-section__note">{commander.directiveOverride}</p>
          )}
          {conversion && <p className="ai-section__note">{conversion}</p>}
          <p className="ai-section__text">{card.effect || 'Sem efeito adicional.'}</p>
          {card.note && <p className="ai-section__note">{card.note}</p>}
        </section>

        <section className="hud ai-section">
          <div className="ai-section__label">
            <span className="step">2</span>Espelhamento
          </div>
          <p className="ai-section__text">
            {opening
              ? position === 2
                ? 'O Automa joga primeiro: revele 1 carta de Ação no 2º planeta aberto e avance 1 espaço.'
                : 'O Automa joga primeiro: revele 1 carta de Ação no planeta mais à esquerda e avance 1 espaço.'
              : position === 2
              ? 'Revele 1 carta de Ação só no Planeta Prioritário e avance 1 espaço. O espelho não se repete.'
              : 'Revele 1 carta de Ação em cada planeta aberto onde você baixou carta de Ação no seu último turno (ou 1 só no Planeta Prioritário, se você não baixou nenhuma; cartas de Planeta não contam) e avance 1 espaço em cada.'}
          </p>
        </section>

        <section
          className={`hud ai-section ai-section--pressure${skip ? ' ai-section--skipped' : ''}`}
        >
          <div className="ai-section__label">
            <span className="step">3</span>Pressão · {skip ? 'não se aplica' : 'após o espelhamento'}
          </div>
          {skip && <p className="ai-section__skip">{skip}</p>}
          <p className="ai-section__text">
            {skip ? <s>{card.pressure}</s> : card.pressure}
          </p>
        </section>

        <footer className="ai-card__foot">
          <span>{role}</span>
          <span>{isLatest ? `Turno ${turn}` : `Turno ${turn} · revisão`}</span>
        </footer>
      </article>
    </div>
  )
}

function EmptyStage({
  onDraw,
  drawLabel,
  commander,
  setupNotes,
  automaFirst,
}: {
  onDraw: () => void
  drawLabel: string
  commander: Commander
  setupNotes: string[]
  automaFirst: boolean
}) {
  return (
    <div className="hud empty">
      <div className="empty__radar" aria-hidden="true" />
      <h3>Preparação do Automa</h3>
      <ul className="setup-list">
        <li>Abra 2 planetas no centro da mesa.</li>
        <li>Posicione os 3 marcadores de Expansão da facção oposta para o Automa.</li>
        <li>
          Carta de Recursos do Automa em 2 Energia / 2 Minério, salvo ajuste do Comandante.
        </li>
        <li>Crie ao lado a Reserva de Planetas do Automa.</li>
        <li>O Automa revela cartas do mesmo Baralho de Ação do jogo base, sem mão própria.</li>
        {setupNotes.map((n) => (
          <li key={n} className="setup-list__extra">
            {n}
          </li>
        ))}
      </ul>
      <p>
        Comandante: <b>{commander.name}</b>. O baralho de IA já está embaralhado.{' '}
        {automaFirst
          ? 'No Impossível o Automa joga primeiro: revele o turno dele antes de jogar o seu.'
          : 'Sorteie o primeiro jogador. Se o Automa começar, revele o turno dele já: sem carta de Ação sua para espelhar, ele joga no Planeta Prioritário.'}
      </p>
      <button type="button" className="btn btn--xl" onClick={onDraw}>
        {Icons.draw}
        {drawLabel}
      </button>
      <p style={{ fontSize: '0.85rem' }}>Atalho: Espaço ou Enter</p>
    </div>
  )
}

function CommanderSummary({ commander }: { commander: Commander }) {
  return (
    <div className="commander-mini">
      <div className="commander-mini__focus">
        {commander.focus}
        {commander.focusDetail && ` (${commander.focusDetail})`}
      </div>
      <h4>Regra Passiva</h4>
      <p>{commander.passiveRule}</p>
      <h4>Prioridade</h4>
      <p>{commander.priority}</p>
      {commander.conversion && (
        <>
          <h4>Conversão</h4>
          <p>{commander.conversion.rule}</p>
        </>
      )}
    </div>
  )
}

/* ==========================================================================
   Modal de configuração
   ========================================================================== */

function SetupModal({
  initialCommanderId,
  initialDifficultyId,
  canCancel,
  onCancel,
  onConfirm,
}: {
  initialCommanderId: string
  initialDifficultyId: string
  canCancel: boolean
  onCancel: () => void
  onConfirm: (commanderId: string, difficultyId: string, restart: boolean) => void
}) {
  const [commanderId, setCommanderId] = useState(initialCommanderId)
  const [difficultyId, setDifficultyId] = useState(initialDifficultyId)
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    dialogRef.current?.querySelector<HTMLInputElement>('input:checked')?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && canCancel) onCancel()
    }
    window.addEventListener('keydown', onKey)
    const { overflow } = document.body.style
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = overflow
      if (prev?.isConnected) prev.focus()
    }
  }, [canCancel, onCancel])

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && canCancel) onCancel()
      }}
    >
      <div
        ref={dialogRef}
        className="hud modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="setup-title"
      >
        <div className="modal__head">
          <div>
            <span className="eyebrow">Preparação da missão</span>
            <h2 id="setup-title">Configurar Automa</h2>
          </div>
          {canCancel && (
            <button type="button" className="icon-btn" onClick={onCancel} aria-label="Fechar">
              {Icons.close}
            </button>
          )}
        </div>

        <fieldset className="field">
          <legend>Comandante</legend>
          <div className="options">
            {COMMANDERS.map((c) => (
              <label key={c.id} className="hud option">
                <input
                  type="radio"
                  name="commander"
                  value={c.id}
                  checked={commanderId === c.id}
                  onChange={() => setCommanderId(c.id)}
                />
                <span className="option__title">{c.name}</span>
                <span className="option__meta">{c.archetype}</span>
                <span className="option__desc">
                  {c.focus}
                  {c.focusDetail && ` (${c.focusDetail})`}
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="field">
          <legend>Nível de Dificuldade</legend>
          <div className="options">
            {DIFFICULTIES.map((d) => (
              <label key={d.id} className="hud option">
                <input
                  type="radio"
                  name="difficulty"
                  value={d.id}
                  checked={difficultyId === d.id}
                  onChange={() => setDifficultyId(d.id)}
                />
                <span className="option__title">
                  {d.name}
                  <DifficultyDots level={d.level} />
                </span>
                <span className="option__desc">{d.description}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <div className="modal__foot">
          {canCancel && (
            <button
              type="button"
              className="btn btn--ghost"
              onClick={() => onConfirm(commanderId, difficultyId, false)}
            >
              Aplicar sem reiniciar
            </button>
          )}
          <button
            type="button"
            className="btn"
            onClick={() => onConfirm(commanderId, difficultyId, true)}
          >
            {Icons.play}
            {canCancel ? 'Nova partida' : 'Iniciar partida'}
          </button>
        </div>
      </div>
    </div>
  )
}

/* ==========================================================================
   Página: Regras do Bot — Manual do Modo Solo (Protocolo Asteria)
   ========================================================================== */

function Placeholder({ children }: { children?: ReactNode }) {
  return (
    <div className="hud placeholder">
      <strong>Regras da casa</strong>
      {children ?? 'Espaço reservado: cole aqui as suas regras para esta seção.'}
    </div>
  )
}

function RuleSection({
  idx,
  title,
  defaultOpen,
  children,
}: {
  idx: number
  title: string
  defaultOpen?: boolean
  children: ReactNode
}) {
  return (
    <details className="hud rule" open={defaultOpen}>
      <summary>
        <span className="rule__idx">{pad(idx)}</span>
        <h3>{title}</h3>
        <span className="rule__chev">{Icons.chevron}</span>
      </summary>
      <div className="rule__body">{children}</div>
    </details>
  )
}

const VICTORIES = [
  {
    name: 'Vitória Militar',
    points: 3,
    how: 'Domina 3 planetas vencendo Conflitos (vence imediatamente).',
  },
  {
    name: 'Vitória de Exploração',
    points: 2,
    how: 'Há 3 planetas abertos na mesa e o Automa tem 3 planetas na Reserva (Kairos Solis: 2).',
  },
  {
    name: 'Vitória Tecnológica',
    points: 2,
    how: 'Tem 3 cartas Expandir na área (Lyra-9: 4) e 1 carta de Ação ativa (qualquer cor) em cada planeta aberto.',
  },
  {
    name: 'Vitória Econômica',
    points: 1,
    how: 'Alcança 9 Energia e 9 Minério. Pontua 1 vez por partida; ao marcar, zera os dois marcadores.',
  },
]

/** Manual Solo v2, seção 12: vitória do Automa (média dos perfis hábil e casual). */
const BALANCE = [
  { commander: 'Modo Genérico', rates: ['35%', '49%', '66%', '83%'] },
  { commander: 'Valerius Vex (Bélico)', rates: ['38%', '49%', '66%', '83%'] },
  { commander: 'Kairos Solis (Cartógrafo)', rates: ['35%', '50%', '66%', '82%'] },
  { commander: 'Lyra-9 (Engenheira)', rates: ['39%', '50%', '67%', '82%'] },
  { commander: 'Magnus Vantage (Magnata)', rates: ['36%', '49%', '67%', '82%'] },
]

/** Manual Solo v2, seção 12: faixas por perfil de jogador. */
const BALANCE_PROFILES = [
  { level: 'Iniciante', skilled: '26–31%', casual: '43–47%' },
  { level: 'Padrão', skilled: '40–44%', casual: '56–59%' },
  { level: 'Veterano', skilled: '58–60%', casual: '72–75%' },
  { level: 'Impossível', skilled: '77–78%', casual: '86–90%' },
]

/** Manual Solo v2, seção 11: decisões do autor que valem como regra. */
const CLARIFICATIONS: ReactNode[] = [
  <>
    <b>Gatilho do Conflito:</b> só há Conflito quando os marcadores estão{' '}
    <b>no mesmo espaço</b> do planeta. Estar no espaço adjacente não basta.
  </>,
  <>
    <b>Impossível:</b> o Automa sempre joga primeiro. No Turno 1, a 1ª Carta de IA atua no
    planeta mais à esquerda e a 2ª no 2º planeta aberto.
  </>,
  <>
    <b>Carta de Ação 25 (borda Exterminar, "Oponente [girar]. Não resolva seus efeitos"):</b>{' '}
    você gira a carta livre do oponente. O novo lado não resolve efeitos.
  </>,
  <>
    <b>Bônus de Força das bordas Expandir em Conflito</b> (ex.: "+2 Força", "Se possuir menos
    Força: +2"): só valem enquanto a carta está no planeta. Depois de ir para a área de jogo, a
    carta não soma esse bônus.
  </>,
  <>
    <b>Valerius Vex:</b> a troca de borda substitui só a Diretriz. O Efeito Adicional e a
    Pressão da Carta de IA continuam valendo (ex.: a 03 abre um planeta, a 02 e a 08 dão
    recursos, a 04 dá +1 de Força). A única exceção é a Pressão da Carta de IA 07, que Vex
    ignora.
  </>,
  <>
    <b>Kairos Solis, "planeta vazio":</b> planeta sem marcador de nenhum dos dois jogadores.
  </>,
  <>
    <b>Carta de Ação 17 (borda Exterminar, "O oponente deve recuar 1 espaço em qualquer planeta"):</b>{' '}
    quem recua escolhe o planeta. Quando o Automa recua, ele recua no planeta mais longe de
    Conflito.
  </>,
  <>
    <b>Fase 1 (Coleta):</b> as cartas Expandir que contam são as da{' '}
    <b>área de jogo do Automa</b>, não as suas.
  </>,
  <>
    <b>Espelhamento:</b> o Automa revela cartas só nos planetas onde você baixou carta de Ação no
    seu último turno. Ele usa o Planeta Prioritário só quando você não baixou carta de Ação em
    nenhum planeta.
  </>,
  <>
    <b>2ª Carta de IA:</b> age apenas no Planeta Prioritário.
  </>,
  <>
    <b>Efeito e Pressão:</b> cada Carta de IA aplica seu Efeito Adicional e sua Pressão 1 vez.
  </>,
  <>
    <b>Vitórias não-militares do Automa:</b> são verificadas ao final da Fase 3. A Vitória
    Militar é imediata.
  </>,
  <>
    <b>Pressão sobre cartas de Planeta (02, 03, 07, 08):</b> afeta a carta de Planeta de menor
    Força na sua mão. Em empate, você escolhe qual.
  </>,
  <>
    <b>Carta de Ação 38:</b> a última carta de Ação (borda Exterminar com "+2 Força para cada
    Extrair que possuir") é a nº 38. O número no canto parece "30", mas a nº 30 é outra carta.
  </>,
]

function RulesPage() {
  return (
    <section className="page page--narrow" aria-labelledby="rules-title">
      <div className="page-head">
        <div>
          <span className="eyebrow">Manual Solo v2 · Ação Espelho</span>
          <h2 id="rules-title">Regras do Bot</h2>
        </div>
        <a className="btn btn--ghost btn--sm" href={manualSoloUrl} target="_blank" rel="noreferrer">
          {Icons.rules}
          Manual em PDF
        </a>
      </div>

      <p className="rules__intro">
        O Protocolo Asteria é um modo solo em que o Automa <b>espelha a sua presença</b> nos
        planetas usando o próprio <b>Baralho de Ação</b> do jogo base. O Automa não tem mão oculta
        e não paga custos. A cada turno, uma Carta de IA dirige a jogada: ela define qual{' '}
        <b>borda</b> das cartas reveladas será ativada (a <b>Diretriz</b>), aplica um efeito
        adicional e um efeito de <b>Pressão</b>. Tudo o que este manual não altera segue as regras
        do jogo base <i>Asteria</i>.
      </p>

      <div className="rules">
        <RuleSection idx={1} title="Preparação" defaultOpen>
          <p>A preparação é igual à do jogo base, com estes ajustes para o Automa:</p>
          <ol>
            <li>
              <b>Mesa base:</b> embaralhe os baralhos de Planetas e de Ação. Abra 2 planetas no
              centro da mesa.
            </li>
            <li>
              <b>Você:</b> escolha sua facção e pegue a mão inicial (3 cartas de Ação + 1 carta de
              Planeta), a Carta de Recursos em 2 Energia / 2 Minério, a Carta de Objetivo e seus
              marcadores.
            </li>
            <li>
              <b>Automa:</b> posicione os 3 marcadores de Expansão da facção oposta e a Carta de
              Recursos em 2/2 (Magnus Vantage começa em 4/4). Separe ao lado um espaço chamado{' '}
              <b>Reserva de Planetas</b>.
            </li>
            <li>
              <b>Baralho de IA:</b> escolha 1 Carta de Comandante (ou jogue no Modo Genérico) e
              embaralhe as {AI_CARDS.length} Cartas de IA. O app faz isso por você.
            </li>
            <li>
              <b>Ajustes de Comandante e nível:</b>
              <ul>
                <li>
                  Kairos Solis: coloque 1 carta do topo do Baralho de Planetas na Reserva de
                  Planetas.
                </li>
                <li>
                  Impossível: coloque um marcador do Automa no 1º espaço do planeta mais à
                  esquerda.
                </li>
              </ul>
            </li>
            <li>
              <b>Primeiro jogador:</b> sorteie, como no jogo base. No <b>Impossível</b>, o Automa
              sempre joga primeiro.
            </li>
          </ol>
        </RuleSection>

        <RuleSection idx={2} title="Fluxo do Turno do Automa" defaultOpen>
          <p>O Automa joga em turnos alternados com você. O turno dele tem 3 fases, sempre nesta ordem.</p>
          <div className="flow">
            <div className="hud flow__step">
              <b>Fase 1 · Coleta</b>Recursos do Automa.
            </div>
            <div className="hud flow__step">
              <b>Fase 2 · Diretriz</b>Ação Espelho.
            </div>
            <div className="hud hud--red flow__step is-red">
              <b>Fase 3 · Conflito</b>Conflito e manutenção.
            </div>
          </div>
          <ol>
            <li>
              <b>Coleta.</b> O Automa ganha +1 recurso (sempre no recurso de menor valor na
              trilha) para cada carta com borda <b>Extrair (Azul)</b> dele em jogo nos planetas e
              para cada carta <b>Expandir (Verde)</b> na <b>área de jogo do Automa</b>.
            </li>
            <li>
              <b>Diretriz e Espelhamento (Ação Espelho).</b> Toque em <b>Próxima Carta</b> (ou{' '}
              <b>Próximas 2 Cartas</b>) para revelar a Carta de IA. Resolva nesta ordem:
              <ol>
                <li>
                  <b>Diretriz e Efeito.</b> A borda indicada na carta é a <b>Diretriz do turno</b>{' '}
                  (Extrair, Expandir, Explorar ou Exterminar). Aplique o Efeito Adicional da carta,
                  se houver.
                </li>
                <li>
                  <b>Espelhamento.</b> Para cada planeta aberto onde você baixou uma{' '}
                  <b>carta de Ação</b> no seu último turno, revele 1 carta do topo do Baralho de
                  Ação para o Automa nesse planeta, ativada na borda da Diretriz (ou na borda
                  definida pela regra do Comandante). Cartas de Planeta jogadas da mão não contam.
                  <ul>
                    <li>
                      Se você não baixou carta de Ação em nenhum planeta, revele 1 carta apenas no{' '}
                      <b>Planeta Prioritário</b>.
                    </li>
                    <li>Avance o marcador do Automa 1 espaço em cada planeta onde ele revelou carta.</li>
                    <li>
                      Ignore custos e textos escritos das cartas reveladas. Use só a{' '}
                      <b>cor da borda</b> e o <b>valor de Força</b> (naves) dela.
                    </li>
                  </ul>
                </li>
                <li>
                  <b>Pressão.</b> Depois do espelhamento, verifique a Pressão da Carta de IA e
                  aplique-a 1 vez, se a condição for atendida.
                </li>
              </ol>
            </li>
            <li>
              <b>Conflito e Manutenção.</b>
              <ol>
                <li>
                  Se um marcador do Automa e um seu estiverem <b>no mesmo espaço</b> de um planeta,
                  resolva o Conflito.
                </li>
                <li>
                  Depois do Conflito, as cartas Expandir (Verde) do Automa naquele planeta vão para
                  a área de jogo dele (limite de 3, ou 4 para Lyra-9). As demais vão para o descarte
                  comum.
                </li>
                <li>
                  Se o Baralho de Ação ou o Baralho de IA acabar, embaralhe o respectivo descarte
                  para formar um novo baralho.
                </li>
                <li>Ao final da Fase 3, verifique as vitórias não-militares do Automa.</li>
              </ol>
            </li>
          </ol>
        </RuleSection>

        <RuleSection idx={3} title="Prioridade de Planeta">
          <p>
            O <b>Planeta Prioritário</b> é um único planeta aberto, escolhido assim:
          </p>
          <table>
            <thead>
              <tr>
                <th>Situação</th>
                <th>Planeta Prioritário</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Com Comandante</td>
                <td>Planeta definido pela Prioridade do Comandante (seção 6).</td>
              </tr>
              <tr>
                <td>Modo Genérico</td>
                <td>Planeta aberto onde você está mais avançado.</td>
              </tr>
              <tr>
                <td>Empate (qualquer caso)</td>
                <td>Planeta aberto mais à esquerda.</td>
              </tr>
            </tbody>
          </table>
          <p>
            Os termos "Planeta Prioritário" (Carta de IA 04) e "planeta alvo" (Carta de IA 06) se
            referem sempre a esse mesmo planeta.
          </p>
        </RuleSection>

        <RuleSection idx={4} title="Turnos com 2 Cartas de IA">
          <p>
            No <b>Veterano</b> (turnos pares) e no <b>Impossível</b> (todos os turnos), o Automa
            revela 2 Cartas de IA e as resolve em sequência:
          </p>
          <table>
            <thead>
              <tr>
                <th>Carta</th>
                <th>O que faz</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>1ª Carta de IA</td>
                <td>
                  Passos 1, 2 e 3 completos: Diretriz, efeito, espelhamento completo e Pressão.
                </td>
              </tr>
              <tr>
                <td>2ª Carta de IA</td>
                <td>
                  Sua própria Diretriz, efeito e Pressão, mas revela 1 carta de Ação{' '}
                  <b>apenas no Planeta Prioritário</b> (não repete o espelhamento).
                </td>
              </tr>
            </tbody>
          </table>
          <p>Cada Carta de IA aplica o próprio Efeito Adicional e a própria Pressão 1 vez.</p>
          <p>
            <b>Turno 1 do Impossível:</b> o Automa joga primeiro. A 1ª Carta de IA atua no planeta
            mais à esquerda e a 2ª atua no 2º planeta aberto.
          </p>
        </RuleSection>

        <RuleSection idx={5} title="Resolução de Conflitos">
          <ul>
            <li>
              <b>Você:</b> soma das suas cartas ativadas no planeta + efeitos + (opcional) 1 carta
              de Planeta da mão.
            </li>
            <li>
              <b>Automa:</b> soma da Força das bordas ativadas nas cartas dele naquele planeta +
              bônus das Cartas de IA (ex.: 04 e 05) + bônus do Comandante ou do Modo Genérico +
              bônus de dificuldade + Blefe do Bot.
            </li>
            <li>
              <b>O Blefe do Bot:</b> se houver cartas na Reserva de Planetas, o Automa descarta 1 e
              soma a Força dela ao Conflito. Se a Reserva estiver vazia, ele vira a carta do topo do
              Baralho de Planetas, soma o valor de ataque dela e a descarta.
            </li>
            <li>
              <b>Desempate e pós-conflito:</b> em empate, vence quem iniciou o Conflito (quem moveu
              o marcador nesse turno). O vencedor domina o planeta. Ambos guardam suas cartas
              Expandir na área de jogo (limite de 3, ou 4 para Lyra-9).
            </li>
          </ul>
        </RuleSection>

        <RuleSection idx={6} title="Comandantes e Modo Genérico">
          <p>"Na área" e "ativas" referem-se sempre às cartas guardadas na área de jogo do Automa.</p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Comandante</th>
                  <th>Regra Passiva</th>
                  <th>Prioridade</th>
                  <th>Conversão</th>
                </tr>
              </thead>
              <tbody>
                {[...COMMANDERS.slice(1), COMMANDERS[0]].map((c) => (
                  <tr key={c.id}>
                    <td>
                      <b>{c.name}</b>
                      <br />
                      {c.id === 'generico' ? c.archetype : `${c.archetype} · ${c.focus}`}
                    </td>
                    <td>{c.passiveRule}</td>
                    <td>{c.priority}</td>
                    <td>{c.conversion?.rule ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </RuleSection>

        <RuleSection idx={7} title="Baralho de IA (Referência Completa)">
          <p>
            "Você" é o jogador humano. Nas Pressões sobre cartas de Planeta, a carta afetada é
            sempre a de <b>menor Força</b>; em empate, você escolhe.
          </p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Carta de IA</th>
                  <th>Efeito Adicional</th>
                  <th>Pressão</th>
                  <th>Exceções</th>
                </tr>
              </thead>
              <tbody>
                {AI_CARDS.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <b>
                        {pad(c.id)} · {c.title}
                      </b>
                      <br />
                      {c.directive.charAt(0) + c.directive.slice(1).toLowerCase()} (
                      {DIRECTIVE_COLOR[c.directive].name})
                    </td>
                    <td>{c.effect || 'Sem efeito adicional.'}</td>
                    <td>{c.pressure}</td>
                    <td>{c.exceptions ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            Com <b>Valerius Vex</b>, a borda das cartas reveladas vem da regra dele (maior Força),
            mas o Efeito Adicional e a Pressão da Carta de IA continuam valendo (exceto a Pressão
            da 07).
          </p>
          <ul>
            <li>
              Quando a Pressão de uma carta não vale na partida (nível ou Comandante), o app a
              mostra riscada, com o motivo.
            </li>
            <li>
              O app revela as cartas sem repetição até o baralho acabar e então reembaralha sozinho
              (Fase 3).
            </li>
            <li>
              Se o turno pedir 2 cartas e só restar 1, o app revela a última, reembaralha as
              outras e completa o turno com uma carta diferente.
            </li>
            <li>
              <b>Embaralhar / Reiniciar</b> devolve todas as cartas ao baralho a qualquer momento.
              O histórico de turnos é mantido. Toque num turno para revê-lo.
            </li>
          </ul>
        </RuleSection>

        <RuleSection idx={8} title="Condições de Vitória">
          <p>
            Você vence ao somar <b>3 pontos</b> na sua Carta de Objetivo, como no jogo base.
          </p>
          <p>
            O Automa vence ao somar 3 pontos combinando as conquistas abaixo. Cada conquista pontua
            só 1 vez. A Vitória Militar é imediata; as demais são verificadas ao final da Fase 3 do
            turno do Automa. Em empate no mesmo turno, vence o jogador da vez.
          </p>
          <table>
            <thead>
              <tr>
                <th>Conquista</th>
                <th>Pts</th>
                <th>Requisito para o Automa</th>
              </tr>
            </thead>
            <tbody>
              {VICTORIES.map((v) => (
                <tr key={v.name}>
                  <td>
                    <b>{v.name}</b>
                  </td>
                  <td>{v.points}</td>
                  <td>{v.how}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </RuleSection>

        <RuleSection idx={9} title="Níveis de Dificuldade">
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Nível</th>
                  <th>Cartas de IA por turno</th>
                  <th>Bônus de Força em Conflitos</th>
                  <th>Regras extras</th>
                </tr>
              </thead>
              <tbody>
                {DIFFICULTIES.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <b>{d.name}</b> ({d.label})
                      <DifficultyDots level={d.level} />
                    </td>
                    <td>{d.table.cards}</td>
                    <td>{d.table.bonus}</td>
                    <td>{d.table.extra}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            O bônus de nível soma-se aos bônus do Comandante ou do Modo Genérico. Exemplo: no
            Veterano, o Modo Genérico recebe +3 +1 = +4 de Força em Conflitos.
          </p>
        </RuleSection>

        <RuleSection idx={10} title="Esclarecimentos">
          <p>Decisões do autor que valem como regra:</p>
          <ol>
            {CLARIFICATIONS.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ol>
        </RuleSection>

        <RuleSection idx={11} title="Referência de Balanceamento">
          <p>
            Taxa de vitória do Automa por nível e Comandante. Os números vêm de simulações Monte
            Carlo com o baralho real (38 cartas de Ação e 14 de Planeta), 3.000 partidas por
            combinação, contra dois perfis de jogador simulado: um jogador hábil e um casual. Cada
            célula é a média dos dois perfis.
          </p>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Comandante</th>
                  {DIFFICULTIES.map((d) => (
                    <th key={d.id}>{d.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {BALANCE.map((b) => (
                  <tr key={b.commander}>
                    <td>
                      <b>{b.commander}</b>
                    </td>
                    {b.rates.map((r, i) => (
                      <td key={i}>{r}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>Os 5 modos ficam a até 4 pontos percentuais uns dos outros em cada nível.</p>
          <p>Por perfil de jogador, a vitória do Automa fica nestas faixas:</p>
          <table>
            <thead>
              <tr>
                <th>Nível</th>
                <th>Contra o jogador hábil</th>
                <th>Contra o jogador casual</th>
              </tr>
            </thead>
            <tbody>
              {BALANCE_PROFILES.map((b) => (
                <tr key={b.level}>
                  <td>
                    <b>{b.level}</b>
                  </td>
                  <td>{b.skilled}</td>
                  <td>{b.casual}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </RuleSection>

        <RuleSection idx={12} title="Pontos em Aberto">
          <p>Itens que as fontes não definem:</p>
          <ol>
            <li>
              <b>Quem escolhe o recurso perdido</b> na Pressão da Carta de IA 01 ("perde 1
              recurso") e na da 04 ("perde 2 recursos"), e quem escolhe entre descartar 1 carta de
              Ação ou perder 2 recursos na 04.
            </li>
            <li>
              <b>Lado do planeta aberto pelo Automa</b> (Efeito Adicional da Carta de IA 03): o jogo
              base manda quem abriu o planeta escolher o lado, mas não há regra para o Automa
              escolher.
            </li>
          </ol>
        </RuleSection>

        <RuleSection idx={13} title="Regras da Casa">
          <Placeholder>Espaço reservado: cole aqui as suas regras da casa.</Placeholder>
        </RuleSection>
      </div>
    </section>
  )
}

/* ==========================================================================
   Página: Créditos
   ========================================================================== */

function CreditsPage() {
  return (
    <section className="page credits" aria-labelledby="credits-title">
      <div className="glow">
        <div className="hud credits__card">
          <AsteriaMark className="credits__mark" />
          <span className="eyebrow" id="credits-title">
            Créditos
          </span>
          <h2 className="credits__name">Bruno Vercelino da Hora</h2>
          <div className="credits__handle">@brunodahora</div>
          <div className="credits__roles">
            <span className="hud tag">Design do Automa</span>
            <span className="hud tag">Cartas de IA</span>
            <span className="hud tag">Desenvolvimento do App</span>
          </div>
          <div className="credits__divider" />
          <p className="credits__note">
            Modo solo não oficial (<b>Protocolo Asteria</b>) idealizado e desenvolvido por Bruno
            Vercelino da Hora (brunodahora) para o jogo de cartas <b>Asteria</b> (de Augusto
            Rocha, Glyp Games / MeepleBR). Ferramenta feita por fã, sem vínculo com a editora. Ela
            não substitui o manual do jogo.
          </p>
          <div className="credits__links">
            <a className="btn btn--ghost btn--sm" href={LINKS.github} target="_blank" rel="noreferrer">
              {Icons.github}
              GitHub
            </a>
            {LINKS.boardGameGeek ? (
              <a
                className="btn btn--ghost btn--sm"
                href={LINKS.boardGameGeek}
                target="_blank"
                rel="noreferrer"
              >
                {Icons.dice}
                BoardGameGeek
              </a>
            ) : (
              <button type="button" className="btn btn--ghost btn--sm" disabled>
                {Icons.dice}
                BoardGameGeek (em breve)
              </button>
            )}
          </div>
          <div className="credits__version">Versão {APP_VERSION} · Funciona offline</div>
        </div>
      </div>
    </section>
  )
}
