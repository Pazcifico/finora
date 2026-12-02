import i18n from "i18next";
import { intelligenceEn, intelligencePt } from "./intelligenceText";
import { initReactI18next } from "react-i18next";
import { readStorage } from "./demo";
import { accountEn, accountPt } from "./identityText";
import { financeEn, financePt } from "./financeText";
import { planningEn, planningPt } from "./planningText";
import { reportEn, reportPt } from "./reportText";
import { portfolioEn, portfolioPt } from "./portfolioText";

const en = {
  overview: "Overview", transactions: "Transactions", budgets: "Budgets", reports: "Reports",
  assistant: "Finora Intelligence", settings: "Settings", missing: "Page not found",
  workspace: "Workspace", intelligence: "Intelligence", back: "Back to overview",
  demo: "Demo workspace", demoNote: "Fictitious data · Saved in this browser",
  navigation: "Navigation", menu: "Open navigation", collapse: "Collapse sidebar", expand: "Expand sidebar",
  profile: "Profile menu", demoUser: "Alex Morgan", demoRole: "Demo account",
  theme: "Theme", light: "Light", dark: "Dark", language: "Language", currency: "Currency",
  preferences: "Workspace preferences", settingsIntro: "Personalize how Finora looks and displays values.",
  connected: "Backend connected", checking: "Checking backend…", offline: "Backend unavailable", retry: "Retry connection", loading: "Loading dashboard",
  overviewIntro: "Track your cash position, activity and spending in one place.",
  transactionIntro: "Manage the fictitious entries in your workspace.",
  period: "Period", days: "Last {{count}} days", allTime: "All time",
  balance: "Total balance", income: "Income", expense: "Expenses", net: "Net profit",
  allEntries: "Across all recorded periods", vsPrior: "vs. previous period", noPrior: "No prior baseline",
  cashFlow: "Cash flow", cashSubtitle: "Income and expenses grouped by date range",
  spending: "Expense breakdown", spendingSubtitle: "Where your money went", totalExpenses: "Total expenses",
  recent: "Recent transactions", viewAll: "View all", newEntry: "New transaction",
  performance: "Financial performance", margin: "Net margin", performanceNote: "Net profit as a share of income in this period.",
  budgetUsage: "Budget indicators", budgetNote: "Illustrative limits for the selected period.",
  budgetSpent: "{{spent}} of {{limit}}", budgetOnTrack: "On track", budgetNear: "Near limit",
  budgetReached: "Limit reached", budgetOver: "Over limit",
  noExpenses: "No expenses in this period.", noFlow: "No cash activity in this period.",
  search: "Search transactions", category: "Category", direction: "Type", allCategories: "All categories", allTypes: "All types",
  sort: "Sort by", newest: "Newest first", oldest: "Oldest first", largest: "Highest amount", smallest: "Lowest amount",
  description: "Description", date: "Date", amount: "Amount", actions: "Actions",
  edit: "Edit", remove: "Delete", editEntry: "Edit transaction", deleteEntry: "Delete transaction?",
  deleteNote: "“{{name}}” will be removed from your demo workspace.",
  cancel: "Cancel", save: "Save transaction", added: "Transaction added", updated: "Transaction updated", deleted: "Transaction deleted",
  invalid: "Enter a description, a valid date and a positive amount with up to two decimal places.",
  empty: "No transactions found", emptyHint: "Change your filters or add a transaction.",
  previous: "Previous page", next: "Next page", results: "{{from}}–{{to}} of {{total}}",
  sales: "Sales", services: "Services", software: "Software", operations: "Operations", marketing: "Marketing", team: "Team",
  planned: "Planned feature",
  budgetsNote: "Budget management is planned. You can review illustrative budget indicators in Overview.",
  reportsNote: "Financial reports and exports are planned for a later stage.",
  assistantNote: "The AI assistant is planned for a later stage.",
  missingNote: "This address does not point to a Finora page.", skip: "Skip to content",
};

const pt: Record<keyof typeof en, string> = {
  overview: "Visão geral", transactions: "Transações", budgets: "Orçamentos", reports: "Relatórios",
  assistant: "Finora Intelligence", settings: "Configurações", missing: "Página não encontrada",
  workspace: "Área de trabalho", intelligence: "Inteligência", back: "Voltar à visão geral",
  demo: "Ambiente demonstrativo", demoNote: "Dados fictícios · Salvos neste navegador",
  navigation: "Navegação", menu: "Abrir navegação", collapse: "Recolher menu", expand: "Expandir menu",
  profile: "Menu de perfil", demoUser: "Alex Morgan", demoRole: "Conta demonstrativa",
  theme: "Tema", light: "Claro", dark: "Escuro", language: "Idioma", currency: "Moeda",
  preferences: "Preferências da área de trabalho", settingsIntro: "Personalize a aparência e a exibição de valores no Finora.",
  connected: "Backend conectado", checking: "Verificando backend…", offline: "Backend indisponível", retry: "Tentar reconectar", loading: "Carregando painel",
  overviewIntro: "Acompanhe seu caixa, suas movimentações e seus gastos em um só lugar.",
  transactionIntro: "Gerencie os lançamentos fictícios da sua área de trabalho.",
  period: "Período", days: "Últimos {{count}} dias", allTime: "Todo o período",
  balance: "Saldo total", income: "Receitas", expense: "Despesas", net: "Lucro líquido",
  allEntries: "Em todos os períodos registrados", vsPrior: "vs. período anterior", noPrior: "Sem base de comparação",
  cashFlow: "Fluxo de caixa", cashSubtitle: "Receitas e despesas agrupadas por intervalo de datas",
  spending: "Despesas por categoria", spendingSubtitle: "Para onde foi o dinheiro", totalExpenses: "Total de despesas",
  recent: "Transações recentes", viewAll: "Ver todas", newEntry: "Nova transação",
  performance: "Desempenho financeiro", margin: "Margem líquida", performanceNote: "Participação do lucro líquido nas receitas do período.",
  budgetUsage: "Indicadores de orçamento", budgetNote: "Limites ilustrativos para o período selecionado.",
  budgetSpent: "{{spent}} de {{limit}}", budgetOnTrack: "Dentro do limite", budgetNear: "Perto do limite",
  budgetReached: "Limite atingido", budgetOver: "Limite ultrapassado",
  noExpenses: "Nenhuma despesa no período.", noFlow: "Nenhuma movimentação no período.",
  search: "Pesquisar transações", category: "Categoria", direction: "Tipo", allCategories: "Todas as categorias", allTypes: "Todos os tipos",
  sort: "Ordenar por", newest: "Mais recentes", oldest: "Mais antigas", largest: "Maior valor", smallest: "Menor valor",
  description: "Descrição", date: "Data", amount: "Valor", actions: "Ações",
  edit: "Editar", remove: "Excluir", editEntry: "Editar transação", deleteEntry: "Excluir transação?",
  deleteNote: "“{{name}}” será removida do ambiente demonstrativo.",
  cancel: "Cancelar", save: "Salvar transação", added: "Transação cadastrada", updated: "Transação atualizada", deleted: "Transação excluída",
  invalid: "Informe uma descrição, uma data válida e um valor positivo com até duas casas decimais.",
  empty: "Nenhuma transação encontrada", emptyHint: "Altere os filtros ou adicione uma transação.",
  previous: "Página anterior", next: "Próxima página", results: "{{from}}–{{to}} de {{total}}",
  sales: "Vendas", services: "Serviços", software: "Software", operations: "Operações", marketing: "Marketing", team: "Equipe",
  planned: "Recurso planejado",
  budgetsNote: "A gestão de orçamentos está planejada. Consulte os indicadores ilustrativos na visão geral.",
  reportsNote: "Relatórios financeiros e exportações estão planejados para uma etapa futura.",
  assistantNote: "O assistente de IA está planejado para uma etapa futura.",
  missingNote: "Este endereço não aponta para uma página do Finora.", skip: "Pular para o conteúdo",
};

void i18n.use(initReactI18next).init({
  resources: {
    "en-US": { translation: { ...en, ...accountEn, ...financeEn, ...planningEn, ...reportEn, ...intelligenceEn, ...portfolioEn } },
    "pt-BR": { translation: { ...pt, ...accountPt, ...financePt, ...planningPt, ...reportPt, ...intelligencePt, ...portfolioPt } },
  },
  lng: readStorage("finora.language") === "pt-BR" ? "pt-BR" : "en-US",
  fallbackLng: "en-US",
  interpolation: { escapeValue: false },
});

export default i18n;
