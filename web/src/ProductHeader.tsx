type Props = {
  home: () => void;
  current?: 'Overview' | 'Quick walkthrough' | 'Operations';
  children?: React.ReactNode;
};

export function BrownInBrand() {
  return <span className="product-brand">
    <span className="product-mark" aria-hidden="true"><i/><i/><i/><i/></span>
    BrownIn
  </span>;
}

export function ProductHeader({ home, current, children }: Props) {
  return <header className="product-header">
    <button className="product-home" aria-label="BrownIn overview" onClick={home}><BrownInBrand /></button>
    {current && <span className="product-location" aria-current="page">{current}</span>}
    <div className="product-links">{children}</div>
  </header>;
}
