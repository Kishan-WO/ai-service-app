// Readable names for the agent's tools. An unknown tool is shown with its own name.
const LABELS = {
  search_docs: 'Search your documents',
  get_current_time: 'Check the time',
  get_exchange_rate: 'Get an exchange rate',
  create_ticket: 'Create a support ticket',
}

export const toolLabel = (name) => LABELS[name] ?? name
