"""Feed configuration for the own-data eval set: one US source (Yahoo Finance) and one India
source (Business Standard). Add sources here; the collector picks them up automatically."""

# Yahoo Finance serves one RSS feed per ticker. Six large caps per GICS sector so the pool
# spreads across sectors instead of following whatever dominates the general news cycle.
US_UNIVERSE = {
    "Technology": ["AAPL", "MSFT", "NVDA", "ORCL", "CRM", "AMD"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "VZ", "T"],
    "Consumer Discretionary": ["AMZN", "TSLA", "HD", "MCD", "NKE", "SBUX"],
    "Consumer Staples": ["WMT", "PG", "KO", "PEP", "COST", "MDLZ"],
    "Energy": ["XOM", "CVX", "COP", "SLB", "OXY", "EOG"],
    "Financials": ["JPM", "BAC", "GS", "MS", "V", "WFC"],
    "Health Care": ["UNH", "JNJ", "LLY", "PFE", "MRK", "ABBV"],
    "Industrials": ["BA", "CAT", "GE", "UPS", "HON", "LMT"],
    "Materials": ["LIN", "FCX", "NEM", "DOW", "APD", "NUE"],
    "Real Estate": ["PLD", "AMT", "O", "SPG", "EQIX", "PSA"],
    "Utilities": ["NEE", "DUK", "SO", "AEP", "D", "EXC"],
}
YAHOO_URL = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US"

# Business Standard section feeds (checked 2026-10-23). Most hold only the last 2-7 days;
# the sparse ones (results, banks, stock-market-news) reach back months or years.
BS_FEEDS = [
    "latest",
    "markets-106",
    "markets/news-10601",
    "markets/stock-market-news-10618",
    "markets/ipo-10611",
    "companies-101",
    "companies/news-10101",
    "companies/results-10105",
    "companies/management-10102",
    "companies/start-ups-10107",
    "economy-102",
    "finance-103",
    "finance/banks-10304",
    "industry-216",
    "industry/auto-21601",
    "technology-108",
]
BS_URL = "https://www.business-standard.com/rss/{feed}.rss"
