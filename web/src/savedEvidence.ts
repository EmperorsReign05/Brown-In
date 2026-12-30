import portfolio from '../../scenarios/portfolio-evidence.json';
import division from './saved-division.json';
import type { Business, Replay } from './DivisionScreen';

if (portfolio.source_fingerprint !== division.source_fingerprint) {
  throw new Error('Bundled Division evidence and pricing are from different revisions.');
}

export const savedPortfolio: Replay = portfolio;
export const savedDivision: { source_fingerprint: string; business: Business } = division;
