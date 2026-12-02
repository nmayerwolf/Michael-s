// Textos estaticos de las paginas de categoria (tomados de los mockups validados).
export const MOVERS: Record<string, { title: string; text: string }[]> = {
  agriculture: [
    { title: "Weather", text: "rain and temperature in the US, Brazil and Argentina during planting and growing seasons" },
    { title: "Supply and demand reports", text: "USDA revisions to production, exports and stocks" },
    { title: "Trade policy", text: "tariffs, export taxes and Chinese buying" },
    { title: "Related markets", text: "soy oil and meal move with soybeans; wheat and corn can substitute for each other" },
  ],
  energy: [
    { title: "Inventories", text: "weekly US crude and gas storage compared with normal" },
    { title: "Production decisions", text: "OPEC+ output and US shale activity" },
    { title: "Economic growth and the US dollar", text: "demand expectations and currency moves" },
    { title: "Weather", text: "cold or hot spells for natural gas demand" },
    { title: "Geopolitics", text: "supply disruptions in producing regions" },
  ],
  metals: [
    { title: "Interest rates and the US dollar", text: "higher real rates and a stronger dollar tend to weigh on gold" },
    { title: "Industrial demand", text: "mainly China: construction, power grids and manufacturing" },
    { title: "Inventories", text: "stocks held in exchange warehouses" },
    { title: "Safe-haven buying", text: "investors seeking protection during market stress" },
  ],
};

export const COMING_UP: Record<string, { title: string; when: string }[]> = {
  agriculture: [
    { title: "USDA WASDE supply and demand report", when: "Monthly" },
    { title: "USDA export sales", when: "Weekly · Thursday" },
    { title: "CFTC fund positioning report", when: "Weekly · Friday" },
  ],
  energy: [
    { title: "EIA weekly petroleum inventories", when: "Weekly · Wednesday" },
    { title: "EIA natural gas storage", when: "Weekly · Thursday" },
    { title: "OPEC monthly oil market report", when: "Monthly" },
  ],
  metals: [
    { title: "CFTC fund positioning report", when: "Weekly · Friday" },
    { title: "US inflation and Fed decisions", when: "Monthly" },
    { title: "China industrial data", when: "Monthly" },
  ],
  overview: [
    { title: "USDA WASDE supply and demand report", when: "Monthly" },
    { title: "EIA weekly petroleum inventories", when: "Weekly · Wednesday" },
    { title: "CFTC fund positioning report", when: "Weekly · Friday" },
  ],
};

export const COMING_NEXT: Record<string, string[]> = {
  agriculture: ["Soybean meal and soybean oil", "Rice, sugar, coffee, cocoa, cotton"],
  energy: ["Gasoline, diesel and heating oil"],
  metals: ["Aluminum, nickel, zinc, lithium"],
};

// Caja "Coming next" de la vista Profesional: temas fuera de la v1.0.
export const PRO_COMING_NEXT = [
  "Supply and demand, stock-to-use (USDA)",
  "Fund positioning (CFTC)",
  "Futures curve and spreads",
  "Weather and crop conditions",
  "6 and 12-month scenarios",
];

export const DISCLAIMER =
  "Market information only. Not investment advice. Forecasts are experimental and can be wrong; past performance does not guarantee future results.";
