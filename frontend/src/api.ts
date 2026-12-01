export type Account = {
  account: string;
  open_lines: number;
  closed_lines: number;
  net_invested: number;
  open_cost: number;
  value: number | null;
  priced_lines: number;
  latent: number | null;
  performance: number | null;
  closed_net: number;
  order_fees: number;
  dividends: number;
  cash_estimate: number;
};

export type Position = {
  account: string;
  isin: string;
  name: string;
  asset_class: string;
  shares: number;
  cost: number;
  average_cost: number | null;
  price: number | null;
  price_date: string | null;
  value: number | null;
  latent: number | null;
  latent_pct: number | null;
  weight: number | null;
  weight_basis: "value" | "cost";
  fees: number;
  realized: number;
  dividends: number;
  first_buy: string | null;
  quote: Quote | null;
  spark: number[];
  halalitude: Halalitude;
  weight_total: number | null;
};

export type HalalitudeStatus = "conforme" | "non_conforme" | "douteux";

/** Compliance status as read by hand in the screening apps, and how fresh it is. */
export type Halalitude = {
  status: HalalitudeStatus | null;
  checked_on: string | null;
  note: string | null;
  age_days: number | null;
  due_on: string | null;
  state: "non_renseigne" | "a_jour" | "a_reverifier";
};

export type ComplianceItem = Halalitude & {
  isin: string;
  name: string;
  group: "detenu" | "cible" | "autre";
  checks: number;
};

export type Compliance = {
  validity_days: number;
  statuses: Record<HalalitudeStatus, string>;
  items: ComplianceItem[];
  summary: { held: number; missing: number; stale: number; not_compliant: number };
};

export type RuleKind = {
  kind: string;
  label: string;
  unit: string;
  bound: "max" | "min";
  help: string;
  per_account?: boolean;
};

export type Rule = {
  id: number;
  kind: string;
  account: string | null;
  value: number;
  valid_from: string;
  valid_to: string | null;
  note: string | null;
};

export type RuleLine = {
  kind: string;
  label: string;
  unit: string;
  bound: "max" | "min";
  account: string | null;
  count: number;
  limit: number | null;
  breaches: number;
  portfolio_value?: number | null;
  minimums?: { account: string | null; value: number }[];
  lines?: { name: string; account: string; weight: number }[];
};

export type Deviation = {
  transaction_id: string;
  date: string;
  quarter: string;
  account: string;
  type: string;
  name: string;
  isin: string | null;
  amount: number;
  fee: number;
  breaches: { kind: string; label: string; detail: string }[];
  reason: string | null;
};

export type RulesState = {
  quarter: string;
  kinds: RuleKind[];
  rules: Rule[];
  current: RuleLine[];
  deviations: Deviation[];
  pending: number;
  has_rules: boolean;
};

export type RoadmapStatus = "idee" | "prevu" | "execute" | "abandonne";

export type RoadmapItem = {
  id: number;
  name: string;
  isin: string | null;
  account: string | null;
  amount: number | null;
  entry_condition: string | null;
  entry_price: number | null;
  thesis: string | null;
  status: RoadmapStatus;
  symbol: string | null;
  last_price: number | null;
  last_price_at: string | null;
  reached: boolean;
  proposed_by: "assistant" | null;
  halalitude: Halalitude | null;
};

export type RoadmapDraft = {
  name: string;
  isin: string;
  account: string;
  amount: string;
  entry_condition: string;
  entry_price: string;
  thesis: string;
  status: RoadmapStatus;
  symbol: string;
};

export type Roadmap = { statuses: Record<RoadmapStatus, string>; items: RoadmapItem[] };

export type GoldLot = {
  id: number;
  label: string;
  grams: number;
  cost: number | null;
  acquired_on: string | null;
  note: string | null;
  value: number | null;
  latent: number | null;
};

export type Gold = {
  lots: GoldLot[];
  grams: number;
  cost: number | null;
  value: number | null;
  latent: number | null;
  latent_pct: number | null;
  eur_per_gram: number | null;
  price_date: string | null;
  fetched_at: string | null;
};

export type GoldDraft = { label: string; grams: string; cost: string; acquired_on: string; note: string };

export type SettingsImport = {
  rules_added: number;
  rules_present: number;
  roadmap_added: number;
  roadmap_present: number;
  context_added: number;
  context_present: number;
};

export type MonthUsage = {
  month: string;
  calls: number;
  tokens_in: number;
  tokens_out: number;
  web_searches: number;
  cost_usd: number;
  cost_eur: number | null;
  budget_eur: number;
  share_of_budget: number;
};

export type KeySource = "coffre" | "environnement" | null;

export type AssistantStatus = {
  configured: boolean;
  key_source: KeySource;
  keys: { gemini: KeySource; anthropic: KeySource };
  models: { id: string; label: string }[];
  default_model: string;
  month: MonthUsage;
};

export type AssistantTurn = {
  role: "assistant";
  text: string;
  at: string;
  model: string | null;
  activity: { label: string; writes: boolean }[];
  sources: { url: string; title: string | null }[];
  usage: { tokens_in: number; tokens_out: number; web_searches: number; cost_usd: number };
};

export type Turn = { role: "user"; text: string; at: string } | AssistantTurn;

export type Conversation = {
  id: number;
  title: string;
  model: string;
  updated_at: string;
  turns: Turn[];
};

export type ConversationSummary = {
  id: number;
  title: string;
  model: string;
  updated_at: string;
  messages: number;
};

/** What the server sends while an answer is being written. */
export type ChatEvent =
  | { type: "text"; text: string }
  | { type: "activity"; label: string; writes?: boolean }
  | { type: "error"; message: string; kind?: string }
  | { type: "done"; conversation: Conversation | null; month: MonthUsage };

export type ContextDocument = { id: number; title: string; content: string; updated_at: string };

export type JournalEntry = {
  id: number;
  decided_on: string;
  title: string;
  body: string | null;
  author: "moi" | "assistant";
};

export type JournalDraft = { title: string; body: string; decided_on: string };

export type Quote = {
  price: number;
  currency: string;
  price_eur: number;
  change: number | null;
  market_time: string | null;
  exchange: string | null;
  delay_minutes: number | null;
  fetched_at: string;
};

export type RefreshOutcome = {
  busy: boolean;
  updated: number;
  skipped: number;
  errors: string[];
  refused: boolean;
  unreachable: boolean;
};

export type Instrument = {
  isin: string;
  name: string;
  held: boolean;
  symbol: string | null;
  exchange: string | null;
  currency: string | null;
  status: "ok" | "manuel" | "introuvable" | null;
  delay_minutes: number | null;
  last_quote: string | null;
  price_days: number;
};

export type Candidate = {
  symbol: string;
  name: string;
  exchange: string;
  kind: string;
  price: number | null;
  currency: string | null;
  price_eur: number | null;
};

export type Candidates = {
  isin: string;
  name: string;
  query: string;
  by: "isin" | "nom";
  candidates: Candidate[];
  last_trade: { date: string; price: number } | null;
};

/** One bar: the close always, the rest of the bar when the source gives it. */
export type Bar = {
  time: number;
  value: number;
  open: number | null;
  high: number | null;
  low: number | null;
  volume: number | null;
};

export type Trade = {
  datetime: string;
  date: string;
  account: string;
  side: "achat" | "vente";
  shares: number;
  price: number | null;
  amount: number;
  fee: number;
};

export type ChartData = {
  isin: string;
  symbol: string;
  range: string;
  /** Currency of the figures: euros when a conversion was asked, else the quotation's. */
  currency: string;
  native_currency: string;
  exchange: string;
  delay_minutes: number | null;
  intraday: boolean;
  points: Bar[];
  averages: { window: number; label: string; points: { time: number; value: number }[] }[];
  /** The user's own trades, each on the bar of its day. */
  trades: (Trade & { time: number })[];
};

export type SecurityStats = {
  currency: string;
  as_of: string;
  price: number;
  previous_close: number | null;
  open: number | null;
  day_low: number | null;
  day_high: number | null;
  year_low: number;
  year_high: number;
  volume: number | null;
  average_volume: number | null;
  changes: { label: string; change: number | null }[];
};

export type SecurityData = {
  isin: string;
  name: string;
  asset_class: string | null;
  held: boolean;
  trades: Trade[];
  stats: SecurityStats | null;
  stats_error: string | null;
};

export type Performance = {
  benchmarks: { id: string; label: string }[];
  benchmark: { id: string; label: string };
  /** Portfolio: chained daily changes from 1. Benchmark: its price, null before the first. */
  points: { date: string; portfolio: number; benchmark: number | null }[];
  priced: boolean;
  error: string | null;
};

export type Allocation = {
  basis: "value" | "cost";
  total: number;
  dimensions: {
    id: string;
    title: string;
    groups: { label: string; amount: number; weight: number | null; lines: number }[];
  }[];
  unclassified: string[];
};

export type ValuePoint = {
  date: string;
  value: number;
  invested: number;
  at_cost: number;
  accounts: Record<string, number>;
};

export type ValueHistory = { points: ValuePoint[]; unpriced: string[] };

export type ClosedLine = {
  account: string;
  isin: string;
  name: string;
  bought: number;
  sold: number;
  gross: number;
  fees: number;
  taxes: number;
  net: number;
  net_pct: number | null;
  first_buy: string | null;
  closed_on: string | null;
  holding_days: number | null;
};

export type Quarter = {
  quarter: string;
  manual_orders: number;
  trades: number;
  order_fees: number;
  deposit_fees: number;
};

export type Report = {
  period: { from: string; to: string } | null;
  transactions: number;
  last_import: string | null;
  accounts: Account[];
  positions: Position[];
  closed: ClosedLine[];
  closed_summary: {
    count: number;
    winners: number;
    bought: number;
    gross: number;
    fees: number;
    taxes: number;
    net: number;
    net_pct: number | null;
  };
  total: { basis: "value" | "cost"; amount: number; lines: number };
  fees: {
    orders: Record<string, number>;
    deposits: number;
    other: number;
    total: number;
    share_of_capital: number | null;
  };
  flows: {
    deposits: number;
    card_spending: number;
    capital_brought_in: number;
    dividends: number;
    interest: number;
    income_taxes: number;
  };
  quarters: Quarter[];
  manual_orders: number;
  anomalies: string[];
};

export type ImportReport = {
  total: number;
  inserted: number;
  already_present: number;
  rejected: string[];
  unknown_types: Record<string, number>;
  date_min: string | null;
  date_max: string | null;
  /** Tickets matched with a transaction of this import, and those left to the user. */
  tickets: { matched: number[]; ambiguous: number[] };
};

export type TRStatus = {
  identifiants: boolean;
  connecte: boolean;
  derniere_synchro?: string;
  positions_lues?: string;
  documents: number;
};

export type TRDocument = { chemin: string; nom: string; dossier: string; taille: number };

export type TRSync = {
  import: ImportReport & { depuis: string; jusqua: string };
  positions: {
    comptes: {
      compte: string;
      libelle: string;
      positions_tr: number;
      ecarts: { isin: string; nom: string; quantite_tr: number; quantite_cockpit: number }[];
    }[];
    types_inconnus: string[];
    pea_trouve: boolean;
    especes: { devise: string; montant: number }[];
  };
};

export type FiscalYear = {
  annee: number;
  declaration: string;
  provisoire: boolean;
  releves: { fichier: string; compte: string }[];
  cases: {
    case: string;
    formulaire: string;
    libelle: string;
    releve_tr: number | null;
    cockpit: number | null;
    ecart: number | null;
    a_verifier: boolean;
  }[];
  ecarts: number;
  plus_values: {
    net_cockpit: number;
    net_sans_frais: number;
    net_tr: number | null;
    frais: number;
    comptes: number;
  };
  cessions: {
    date: string;
    isin: string;
    nom: string;
    quantite: number;
    prix_cession: number;
    prix_revient: number;
    resultat: number;
  }[];
  comptes_3916: {
    compte: string;
    etablissement: string;
    adresse: string;
    obligation: string;
    numero: string;
  }[];
};

export type CicStatement = {
  fichier: string;
  compte: "CIC" | "LIVRET";
  debut: string | null;
  fin: string | null;
  operations: number;
  etat: "importe" | "refuse";
  message: string | null;
};

export type CicState = { dossier: string; releves: CicStatement[] };

export type FlowNode = {
  categorie: number | null;
  nom: string;
  famille: string;
  montant: number;
};

export type Overview = {
  periode: string;
  libelle: string;
  debut: string;
  fin: string;
  sources: FlowNode[];
  emplois: FlowNode[];
  total: number;
  revenus: number;
  depenses: number;
  investi: number;
  a_categoriser: number;
  part_non_depensee: number | null;
  classement: (FlowNode & { part: number | null })[];
};

export type CategoryDetail = {
  categorie: number;
  nom: string;
  libelle: string;
  transactions: { id: string; date: string; libelle: string; compte: string; montant: number }[];
  mois: { mois: string; montant: number }[];
};

export type Treasury = {
  mois: {
    mois: string;
    revenus: number;
    depenses: number;
    investi: number;
    a_categoriser: number;
    net: number;
    cumul_annee: number | null;
  }[];
  cumul_annee: number;
  comptes: { compte: string; nature: string; date: string; solde: number; source: string }[];
  patrimoine_net: number;
  historique: {
    date: string;
    banque: number;
    epargne: number;
    courtier: number;
    titres: number;
    prets: number;
    total: number;
  }[];
  estimation: {
    date_releve: string;
    solde_releve: number;
    echeances: { date: string; libelle: string; montant: number }[];
    fin_de_mois: string;
    estimation: number;
    limites: string[];
  } | null;
};

export type Attention = {
  badges: { tickets: number; regles: number; halalitude: number; revues: number; budget: number };
  a_traiter: { page: string; texte: string }[];
};

export type SnapshotSummary = {
  id: number;
  taken_at: string;
  label: string | null;
  positions: number;
};

export type WatchSource = { titre: string; url: string };

export type WatchTitle = {
  nom: string;
  isin: string;
  faits: { date: string; texte: string; source: WatchSource }[];
  prochain_rendez_vous: { date: string; objet: string; source: WatchSource } | null;
  a_regarder: string | null;
  /** Held line, target of the roadmap, or neither: decided on this machine. */
  suivi: "ligne" | "cible" | null;
};

export type WatchWeek = { semaine: string; du: string; au: string };

/** One reading: both sides argued, what would settle it, and where the balance leans. */
export type WatchReading = {
  hausse: string[];
  baisse: string[];
  signaux: { date: string | null; texte: string }[];
  balance: { sens: "hausse" | "baisse" | "partagée"; confiance: "faible" | "moyenne"; motif: string };
};

export type Watch = {
  weeks: WatchWeek[];
  report:
    | (WatchWeek & {
        macro: { sujet: string; texte: string; sources: WatchSource[] }[];
        titres: WatchTitle[];
        /** An interpretation of the week, absent from the first watches. */
        lecture: {
          marche: WatchReading;
          secteurs: (WatchReading & { secteur: string; suivi: boolean })[];
        } | null;
      })
    | null;
  /** Held companies and targets the watch does not cover. */
  uncovered: string[];
};

/** How past readings fared: each market balance against the benchmark's following week. */
export type ReadingsRecord = {
  benchmark: string;
  rows: {
    semaine: string;
    du: string;
    au: string;
    jusqu_au: string;
    sens: "hausse" | "baisse" | "partagée";
    confiance: "faible" | "moyenne";
    variation: number | null;
    verdict: "juste" | "à côté" | "non notée" | "en attente" | "inconnu";
  }[];
  summary: {
    scored: number;
    right: number;
    /** Weeks, among those scored, when "up every week" would have been right. */
    always_up_right: number;
    unscored: number;
    pending: number;
    enough: boolean;
    minimum: number;
  };
  error: string | null;
};

export type ReviewData = {
  quarter: string;
  name: string;
  from: string;
  to: string;
  as_of: string;
  complete: boolean;
  accounts: {
    account: string;
    label: string;
    open_lines: number;
    net_invested: number;
    value: number | null;
    latent: number | null;
    performance: number | null;
  }[];
  performance:
    | { available: false }
    | {
        available: true;
        from: string;
        to: string;
        start_value: number;
        end_value: number;
        bought: number;
        sold: number;
        gain: number;
        change: number | null;
        at_cost: number;
        benchmark: { label: string; from: string; change: number | null } | null;
      };
  /** Counts and ceilings come ready to show: their units differ from one rule to the next. */
  counters: {
    kind: string;
    label: string;
    count: string;
    limit: string;
    next_limit: string;
    breaches: number;
  }[];
  deviations: {
    date: string;
    name: string;
    account: string;
    side: string;
    amount: number;
    details: string[];
    reason: string | null;
  }[];
  fees: {
    manual_orders: number;
    free_trades: number;
    order_fees: number;
    deposit_fees: number;
    manual_amount: number;
    share_of_amount: number | null;
    total_since_start: number;
    share_of_capital: number | null;
  };
  rotation: { quarter: string; manual_orders: number }[];
  closed: {
    name: string;
    account: string;
    holding_days: number | null;
    net: number;
    net_pct: number | null;
  }[];
  opened: string[];
  positions: {
    name: string;
    account: string;
    value: number | null;
    cost: number;
    latent_pct: number | null;
    weight: number | null;
    halalitude: string;
    halalitude_state: string;
  }[];
  weights_basis: "value" | "cost";
  halalitude: {
    missing: number;
    stale: number;
    not_compliant: number;
    attention: { name: string; status: string; checked_on: string | null; state: string }[];
  };
  roadmap: {
    name: string;
    status: string;
    entry_price: number | null;
    last_price: number | null;
    reached: boolean;
  }[];
  sheets: { date: string; name: string | null; score: number | null; label: string | null }[];
};

export type Review = {
  quarter: string;
  generated_at: string;
  data: ReviewData;
  commentary: string | null;
  commentary_at: string | null;
  conversation_id: number | null;
  conclusions: string | null;
};

export type ReviewListing = {
  reviews: { quarter: string; name: string; generated_at: string; has_commentary: boolean }[];
  quarters: { quarter: string; name: string }[];
  /** The last finished quarter, when it has no review yet. */
  due: { quarter: string; name: string } | null;
};

export type TicketStatus = "brouillon" | "pret" | "execute" | "abandonne";
export type TicketSide = "BUY" | "SELL";
export type TicketOrderType = "marche" | "limite";

/** How a control ends. Only "bloquant" stops a ticket; "motif" asks for a written reason. */
export type ControlState =
  | "ok"
  | "bloquant"
  | "motif"
  | "avertissement"
  | "info"
  | "attente"
  | "erreur";

export type TicketControl = { key: string; label: string; state: ControlState; detail: string };

export type TicketTrade = {
  transaction_id: string;
  date: string;
  shares: number;
  price: number | null;
  amount: number;
  fee: number;
};

export type Ticket = {
  id: number;
  isin: string;
  name: string;
  account: string;
  side: TicketSide;
  shares: number | null;
  order_type: TicketOrderType;
  limit_price: number | null;
  price: number | null;
  price_at: string | null;
  /** The price the amount is counted with: the limit of a limit order, else the indicative price. */
  unit: number | null;
  amount: number | null;
  fee: number;
  fee_share: number | null;
  reason: string | null;
  status: TicketStatus;
  proposed_by: string | null;
  created_at: string;
  ready_at: string | null;
  closed_at: string | null;
  held: number;
  instrument: string | null;
  halalitude: Halalitude;
  target: {
    id: number;
    name: string;
    status: RoadmapStatus;
    thesis: string | null;
    entry_condition: string | null;
  } | null;
  controls: TicketControl[];
  blocked: boolean;
  needs_reason: boolean;
  can_be_ready: boolean;
  stop: string | null;
  candidates: TicketTrade[];
  executed: TicketTrade | null;
};

export type TicketListing = {
  statuses: Record<TicketStatus, string>;
  sides: Record<TicketSide, string>;
  order_types: Record<TicketOrderType, string>;
  default_fee: number;
  tickets: Ticket[];
};

export type TicketDraft = {
  isin?: string;
  name?: string;
  account?: string;
  side?: TicketSide;
  shares?: string | null;
  amount?: string | number;
  order_type?: TicketOrderType;
  limit_price?: string | null;
  price?: string | null;
  fee?: string;
  reason?: string;
  roadmap_item_id?: number | null;
};

export type Cadence = "hebdomadaire" | "quinzaine" | "mensuel" | "trimestriel" | "annuel";
export type SeriesStatus = "suggere" | "confirme" | "ignore";
export type Direction = "depense" | "revenu";

export type Series = {
  id: number;
  libelle: string;
  sens: Direction;
  cadence: Cadence;
  cadence_libelle: string;
  montant: number;
  montant_mensuel: number;
  montant_precedent: number | null;
  hausse_le: string | null;
  variable: boolean;
  montant_min: number | null;
  montant_max: number | null;
  dernier_paiement: string | null;
  prochaine_date: string | null;
  echeance: "prevu" | "proche" | "en_retard" | "interrompu";
  statut: SeriesStatus;
  origine: "detection" | "manuel";
  confiance: number | null;
  occurrences: number;
  confirme_auto: boolean;
  categorie: number | null;
};

export type Budget = {
  date: string;
  depenses_mensuelles: number;
  depenses_actives: number;
  revenus_mensuels: number;
  revenus_actifs: number;
  a_venir_30j: number;
  echeances_30j: number;
  echeances: { serie: number; libelle: string; sens: Direction; date: string; montant: number }[];
  series: Series[];
  suggestions: number;
};

export type Detection = Budget & {
  trouvees: number;
  creees: number;
  mises_a_jour: number;
  confirmees: number;
};

export type SeriesDraft = {
  label: string;
  direction: Direction;
  cadence: Cadence;
  amount: string;
  next_date: string;
  category_id?: number | null;
};

export type Family = "depense" | "revenu" | "investissement" | "interne";

export type Category = {
  id: number;
  nom: string;
  famille: Family;
  parent: number | null;
  archivee: boolean;
};

export type CategoryRule = {
  id: number;
  type: "contient" | "commence" | "egal";
  motif: string;
  categorie: number;
  categorie_nom: string | null;
  priorite: number;
  origine: "manuel" | "appris";
};

export type BudgetTransaction = {
  id: string;
  date: string;
  compte: string;
  type: string;
  libelle: string;
  mcc: string | null;
  montant: number;
  categorie: number | null;
  categorie_nom: string | null;
  famille: Family | null;
  origine: "manuel" | "assistant" | "regle" | "recurrent" | "mcc" | "type" | null;
  proposition: number | null;
  proposition_nom: string | null;
};

export type BudgetTransactions = {
  nombre: number;
  entrees: number;
  sorties: number;
  a_categoriser: number;
  transactions: BudgetTransaction[];
};

export type Envelope = {
  categorie: number;
  nom: string;
  famille: "depense" | "investissement";
  montant: number;
  consomme: number;
  restant: number;
  part: number;
  part_du_mois: number;
  etat: "dans_le_budget" | "depasse" | "en_cours" | "objectif_atteint";
  depuis: string;
};

export type Envelopes = {
  mois: string;
  part_du_mois: number;
  enveloppes: Envelope[];
  total_plafonds: number;
  total_consomme: number;
  depenses_hors_enveloppes: number;
  sans_enveloppe: { id: number; nom: string; famille: "depense" | "investissement" }[];
};

export type BudgetMonth = {
  mois: string;
  mois_precedent: string;
  familles: Record<Family | "a_categoriser", { montant: number; mois_precedent: number }>;
  categories: {
    categorie: number | null;
    nom: string;
    famille: Family | "a_categoriser";
    montant: number;
    mois_precedent: number;
  }[];
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* keep the status text */
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** Send a message and hand each event to `onEvent` as the answer is written. */
async function sendMessage(
  conversationId: number,
  body: { text: string; web_search: boolean; model: string },
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const response = await fetch(`/api/assistant/conversations/${conversationId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok || !response.body) {
    let detail = `Erreur ${response.status}`;
    try {
      const failure = await response.json();
      if (typeof failure.detail === "string") detail = failure.detail;
    } catch {
      /* keep the status text */
    }
    throw new Error(detail);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    // Events are separated by a blank line; the last piece may be incomplete.
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const line = part.split("\n").find((l) => l.startsWith("data: "));
      if (line) onEvent(JSON.parse(line.slice(6)) as ChatEvent);
    }
  }
}

export const api = {
  report: () => request<Report>("/api/report"),
  attention: () => request<Attention>("/api/attention"),
  importCsv: (text: string) =>
    request<ImportReport>("/api/import/csv", {
      method: "POST",
      headers: { "Content-Type": "text/csv" },
      body: text,
    }),
  setPrice: (isin: string, price: string) => request(`/api/prices/${isin}`, json("PUT", { price })),
  refreshQuotes: () => request<RefreshOutcome>("/api/market/refresh", { method: "POST" }),
  loadHistory: () => request<RefreshOutcome>("/api/market/history", { method: "POST" }),
  instruments: () => request<Instrument[]>("/api/market/instruments"),
  setSymbol: (isin: string, symbol: string) =>
    request(`/api/market/instruments/${isin}`, json("PUT", { symbol })),
  candidates: (isin: string) =>
    request<Candidates>(`/api/market/instruments/${isin}/candidates`),
  chart: (isin: string, range: string, inEuros: boolean) =>
    request<ChartData>(
      `/api/market/chart/${isin}?range=${encodeURIComponent(range)}${inEuros ? "&devise=eur" : ""}`,
    ),
  security: (isin: string, inEuros: boolean) =>
    request<SecurityData>(`/api/securities/${isin}${inEuros ? "?devise=eur" : ""}`),
  performance: (benchmark?: string) =>
    request<Performance>(
      `/api/portfolio/performance${benchmark ? `?indice=${encodeURIComponent(benchmark)}` : ""}`,
    ),
  allocation: () => request<Allocation>("/api/portfolio/allocation"),
  valueHistory: () => request<ValueHistory>("/api/portfolio/history"),
  snapshots: () => request<SnapshotSummary[]>("/api/snapshots"),
  takeSnapshot: (label: string) =>
    request<{ id: number }>("/api/snapshots", json("POST", { label: label || null })),

  rules: () => request<RulesState>("/api/rules"),
  setRule: (rule: { kind: string; value: string; valid_from: string; account: string | null }) =>
    request<{ id: number }>("/api/rules", json("POST", rule)),
  deleteRule: (id: number) => request(`/api/rules/${id}`, { method: "DELETE" }),
  setReason: (transactionId: string, reason: string) =>
    request(`/api/deviations/${encodeURIComponent(transactionId)}`, json("PUT", { reason })),

  compliance: () => request<Compliance>("/api/compliance"),
  recordCompliance: (entry: { isin: string; status: string; checked_on: string; note: string }) =>
    request("/api/compliance", json("POST", entry)),

  roadmap: () => request<Roadmap>("/api/roadmap"),
  addRoadmapItem: (item: RoadmapDraft) => request<{ id: number }>("/api/roadmap", json("POST", item)),
  updateRoadmapItem: (id: number, item: RoadmapDraft) =>
    request(`/api/roadmap/${id}`, json("PUT", item)),
  deleteRoadmapItem: (id: number) => request(`/api/roadmap/${id}`, { method: "DELETE" }),
  refreshRoadmapPrices: () =>
    request<{ updated: number; errors: string[]; refused: boolean; unreachable: boolean }>(
      "/api/roadmap/prices",
      { method: "POST" },
    ),

  tickets: () => request<TicketListing>("/api/tickets"),
  ticketSummary: () => request<Record<TicketStatus, number>>("/api/tickets/summary"),
  createTicket: (draft: TicketDraft) => request<Ticket>("/api/tickets", json("POST", draft)),
  updateTicket: (id: number, draft: TicketDraft) =>
    request<Ticket>(`/api/tickets/${id}`, json("PUT", draft)),
  setTicketStatus: (id: number, status: TicketStatus) =>
    request<Ticket>(`/api/tickets/${id}/status`, json("POST", { status })),
  refreshTicketPrice: (id: number) =>
    request<Ticket>(`/api/tickets/${id}/price`, { method: "POST" }),
  matchTicket: (id: number, transactionId: string | null) =>
    request<Ticket>(`/api/tickets/${id}/match`, json("POST", { transaction_id: transactionId })),
  deleteTicket: (id: number) => request(`/api/tickets/${id}`, { method: "DELETE" }),

  budget: () => request<Budget>("/api/budget"),
  detectSeries: () => request<Detection>("/api/budget/detect", { method: "POST" }),
  createSeries: (draft: SeriesDraft) =>
    request<{ id: number }>("/api/budget/series", json("POST", draft)),
  updateSeries: (id: number, draft: Partial<SeriesDraft>) =>
    request<{ id: number }>(`/api/budget/series/${id}`, json("PUT", draft)),
  setSeriesStatus: (id: number, status: SeriesStatus) =>
    request(`/api/budget/series/${id}/status`, json("POST", { status })),
  deleteSeries: (id: number) => request(`/api/budget/series/${id}`, { method: "DELETE" }),

  categories: () => request<Category[]>("/api/budget/categories"),
  createCategory: (data: { nom: string; famille: Family; parent?: number | null }) =>
    request<{ id: number }>("/api/budget/categories", json("POST", data)),
  updateCategory: (id: number, data: { nom?: string; archivee?: boolean }) =>
    request(`/api/budget/categories/${id}`, json("PUT", data)),
  categoryRules: () => request<CategoryRule[]>("/api/budget/rules"),
  createCategoryRule: (data: { type: string; motif: string; categorie: number; priorite?: number }) =>
    request<{ id: number }>("/api/budget/rules", json("POST", data)),
  previewCategoryRule: (data: { type: string; motif: string }) =>
    request<{ nombre: number; exemples: { date: string; libelle: string; montant: number }[] }>(
      "/api/budget/rules/preview",
      json("POST", data),
    ),
  deleteCategoryRule: (id: number) => request(`/api/budget/rules/${id}`, { method: "DELETE" }),
  budgetTransactions: (filters: {
    mois?: string;
    categorie?: number;
    famille?: string;
    q?: string;
    a_categoriser?: boolean;
    compte?: string;
  }) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(filters))
      if (value !== undefined && value !== "" && value !== false) params.set(key, String(value));
    return request<BudgetTransactions>(`/api/budget/transactions?${params}`);
  },
  setTransactionCategory: (id: string, categorie: number | null, apprendre = false) =>
    request<{ regle: { regle: number; transactions: number } | null }>(
      `/api/budget/transactions/${encodeURIComponent(id)}/category`,
      json("PUT", { categorie, apprendre }),
    ),
  acceptSuggestion: (id: string) =>
    request(`/api/budget/suggestions/${encodeURIComponent(id)}/accept`, { method: "POST" }),
  refuseSuggestion: (id: string) =>
    request(`/api/budget/suggestions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  envelopes: (mois: string) => request<Envelopes>(`/api/budget/envelopes?mois=${mois}`),
  envelopeSuggestion: (categorie: number, mois: string) =>
    request<{ montant: number; mois: string[] }>(
      `/api/budget/envelopes/${categorie}/suggestion?mois=${mois}`,
    ),
  setEnvelope: (categorie: number, montant: string, depuis: string) =>
    request(`/api/budget/envelopes/${categorie}`, json("PUT", { montant, depuis })),
  removeEnvelope: (categorie: number, depuis: string) =>
    request(`/api/budget/envelopes/${categorie}?depuis=${depuis}`, { method: "DELETE" }),
  budgetMonth: (mois?: string) =>
    request<BudgetMonth>(`/api/budget/month${mois ? `?mois=${mois}` : ""}`),

  trStatus: () => request<TRStatus>("/api/tr"),
  trSaveCredentials: (phone: string, pin: string) =>
    request("/api/tr/credentials", json("PUT", { phone, pin })),
  trForget: () => request("/api/tr/credentials", { method: "DELETE" }),
  trLogin: () => request<{ code_requis: boolean }>("/api/tr/login", { method: "POST" }),
  trConfirm: (code: string | null) => request("/api/tr/login/confirm", json("POST", { code })),
  trLogout: () => request("/api/tr/logout", { method: "POST" }),
  trSync: () => request<TRSync>("/api/tr/sync", { method: "POST" }),
  trDownloadDocuments: () =>
    request<{ nouveaux: number; documents: TRDocument[] }>("/api/tr/documents", { method: "POST" }),
  trDocuments: () => request<TRDocument[]>("/api/tr/documents"),
  trDocumentUrl: (path: string) => `/api/tr/documents/file?path=${encodeURIComponent(path)}`,

  fiscalYears: () => request<{ annees: number[] }>("/api/fiscal"),
  fiscalYear: (year: number) => request<FiscalYear>(`/api/fiscal/${year}`),
  fiscalExcelUrl: (year: number) => `/api/fiscal/${year}/excel`,

  cic: () => request<CicState>("/api/cic"),
  importCic: () =>
    request<{
      lus: number;
      importes: number;
      refuses: { fichier: string; raison: string }[];
      operations_ajoutees: number;
      deja_presentes: number;
      releves: CicStatement[];
    }>("/api/cic/import", { method: "POST" }),

  overview: (periode: string) =>
    request<Overview>(`/api/budget/overview?periode=${encodeURIComponent(periode)}`),
  overviewCategory: (id: number, periode: string) =>
    request<CategoryDetail>(`/api/budget/overview/${id}?periode=${encodeURIComponent(periode)}`),
  treasury: () => request<Treasury>("/api/budget/treasury"),

  gold: () => request<Gold>("/api/gold"),
  addGoldLot: (lot: GoldDraft) => request<{ id: number }>("/api/gold/lots", json("POST", lot)),
  updateGoldLot: (id: number, lot: GoldDraft) => request(`/api/gold/lots/${id}`, json("PUT", lot)),
  deleteGoldLot: (id: number) => request(`/api/gold/lots/${id}`, { method: "DELETE" }),
  refreshGoldPrice: () => request<Gold>("/api/gold/price", { method: "POST" }),

  assistantStatus: () => request<AssistantStatus>("/api/assistant/status"),
  saveKey: (key: string, provider?: "gemini" | "anthropic") =>
    request<AssistantStatus>("/api/assistant/key", json("PUT", { key, provider })),
  deleteKey: (provider?: "gemini" | "anthropic") =>
    request<AssistantStatus>(
      provider ? `/api/assistant/key?provider=${provider}` : "/api/assistant/key",
      { method: "DELETE" },
    ),
  saveAssistantSettings: (settings: { model?: string; budget_eur?: string }) =>
    request<AssistantStatus>("/api/assistant/settings", json("PUT", settings)),
  contextDocuments: () => request<ContextDocument[]>("/api/assistant/context"),
  saveContextDocument: (title: string, content: string) =>
    request<{ id: number }>("/api/assistant/context", json("PUT", { title, content })),
  deleteContextDocument: (id: number) =>
    request(`/api/assistant/context/${id}`, { method: "DELETE" }),
  conversations: () => request<ConversationSummary[]>("/api/assistant/conversations"),
  conversation: (id: number) => request<Conversation>(`/api/assistant/conversations/${id}`),
  createConversation: (model: string) =>
    request<Conversation>("/api/assistant/conversations", json("POST", { model })),
  deleteConversation: (id: number) =>
    request(`/api/assistant/conversations/${id}`, { method: "DELETE" }),
  sendMessage,

  journal: () => request<JournalEntry[]>("/api/journal"),
  addJournalEntry: (entry: JournalDraft) => request<{ id: number }>("/api/journal", json("POST", entry)),
  updateJournalEntry: (id: number, entry: JournalDraft) =>
    request(`/api/journal/${id}`, json("PUT", entry)),
  deleteJournalEntry: (id: number) => request(`/api/journal/${id}`, { method: "DELETE" }),

  reviews: () => request<ReviewListing>("/api/reviews"),
  review: (quarter: string) => request<Review>(`/api/reviews/${quarter}`),
  generateReview: (quarter: string) => request<Review>("/api/reviews", json("POST", { quarter })),
  saveConclusions: (quarter: string, text: string) =>
    request<Review>(`/api/reviews/${quarter}/conclusions`, json("PUT", { text })),
  commentReview: (quarter: string) =>
    request<Review>(`/api/reviews/${quarter}/commentary`, json("POST", {})),
  readingsRecord: () => request<ReadingsRecord>("/api/veille/bilan"),
  watch: (week?: string) =>
    request<Watch>(`/api/veille${week ? `?semaine=${encodeURIComponent(week)}` : ""}`),

  importSettings: (text: string) =>
    request<SettingsImport>("/api/settings/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: text,
    }),
};
