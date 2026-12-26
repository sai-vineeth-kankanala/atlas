import { highlight, quotesFrom } from './highlight';

describe('highlight', () => {
  it('marks the exact quote the AI used', () => {
    const parts = highlight('Hi Alex. Amount due: $84.17. Thanks', ['Amount due: $84.17']);
    expect(parts).toEqual([
      { text: 'Hi Alex. ', mark: false },
      { text: 'Amount due: $84.17', mark: true },
      { text: '. Thanks', mark: false },
    ]);
  });

  it('ignores quotes that are not in the email', () => {
    expect(highlight('Hello', ['not here'])).toEqual([{ text: 'Hello', mark: false }]);
  });

  it('keeps HTML in emails as plain text', () => {
    const parts = highlight('<script>alert(1)</script> pay $5', ['pay $5']);
    expect(parts[0].text).toBe('<script>alert(1)</script> ');
    expect(parts[0].mark).toBe(false);
  });

  it('reads quote strings from the evidence object', () => {
    expect(quotesFrom({ amount: '$5', due_date: 'Jan 2', other: 3 })).toEqual(['$5', 'Jan 2']);
  });
});
