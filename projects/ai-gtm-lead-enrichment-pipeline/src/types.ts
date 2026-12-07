export interface Lead {
  company: string;
  domain: string;
  contactName: string;
  email: string;
  title: string;
  industry: string;
  employees: number;
  source: string;
}

export interface Signals {
  tech: string[];
  hiring: string[];
  news: string[];
}

export interface Score {
  icpScore: number;
  pains: string[];
  tone: "direct" | "consultative" | "friendly";
  disqualifyReason: string | null;
}
