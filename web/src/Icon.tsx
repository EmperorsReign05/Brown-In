const paths = {
  operations: 'M3 6h18v13H3z M3 10h18 M8 15h2m4 0h3',
  households: 'm3 11 9-7 9 7 M5 10v10h14V10 M10 20v-6h4v6',
  field: 'M4 8h16v12H4z M9 8V5h6v3 M4 13h16 M10 13v2h4v-2',
  business: 'M3 19h18 M5 16v-4h3v4 M11 16V8h3v8 M17 16V4h3v12',
  audit: 'M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6',
  guide: 'M12 6v14 M3 5c4-1 6 0 9 2 3-2 5-3 9-2v13c-4-1-6 0-9 2-3-2-5-3-9-2z',
  quick: 'm13 3-8 11h6l-1 7 9-11h-6l1-7z',
  failure: 'm12 3 10 17H2z M12 9v4m0 3v.1',
  menu: 'M4 6h16 M4 12h16 M4 18h16',
  close: 'm6 6 12 12 M18 6 6 18',
  chevron: 'm6 9 6 6 6-6',
  right: 'M4 12h15m-6-6 6 6-6 6',
  left: 'M20 12H5m6 6-6-6 6-6',
  down: 'M12 4v15m-6-6 6 6 6-6',
  check: 'm5 12 4 4L19 6',
} as const;

export type IconName = keyof typeof paths;

export function Icon({ name, className }: { name: IconName; className?: string }) {
  return <svg className={className ? `icon ${className}` : 'icon'} width="20" height="20" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"
    aria-hidden="true" focusable="false"><path d={paths[name]} /></svg>;
}
