const categories = [
  ["groceries", "Groceries"], ["transportation", "Transportation / gas"], ["events_concerts", "Events & concerts"],
  ["restaurants", "Restaurants"], ["utilities", "Utilities"], ["rent", "Rent"], ["shopping", "Shopping / retail"],
  ["healthcare", "Healthcare / medical"], ["travel", "Travel"]
];
const goals = [["travel","Travel rewards"],["restaurants","Dining"],["groceries","Groceries"],["rent","Rent rewards"],["events_concerts","Concerts & events"],["shopping","Cash back shopping"],["healthcare","Everyday essentials"]];
const categoryAliases = {
  groceries: ["groceries", "supermarkets"],
  transportation: ["transportation", "gas", "ev_charging", "transit"],
  events_concerts: ["events_concerts", "entertainment"],
  restaurants: ["restaurants", "dining"],
  utilities: ["utilities"],
  rent: ["rent"],
  shopping: ["shopping", "retail"],
  healthcare: ["healthcare"],
  travel: ["travel", "flights", "hotels"]
};

function dollars(n){return Number(n||0).toLocaleString(undefined,{style:'currency',currency:'USD',maximumFractionDigits:0});}
function toNumber(value){return Number(value || 0);}
function offerName(card){return card.current_offer?.name || 'No tracked offer';}
function offerMeta(card){
  const offer=card.current_offer || {};
  const checked=offer.last_checked ? `Checked ${offer.last_checked}` : 'Not checked';
  const confidence=offer.source_confidence || 'Source pending';
  const status=offer.status ? `${offer.status.replace('_',' ')}` : 'tracked';
  return `${status} | ${checked} | ${confidence}`;
}

async function loadCards(){
  const cards=await fetch('static/cards.json').then(r=>r.json());
  try {
    const feed=await fetch('static/live_offers.json').then(r=>r.json());
    const offers=Object.fromEntries((feed.offers || []).map(item=>[item.card_name, item.current_offer]));
    cards.forEach(card=>{ if(offers[card.name]) card.current_offer=offers[card.name]; });
  } catch(error) {
    console.warn('Using fallback card offers', error);
  }
  return cards;
}

function normalizeCreditBand(score){
  score=Number(score||0);
  if(score>=760) return 'excellent';
  if(score>=700) return 'good';
  if(score>=660) return 'fair';
  if(score>=580) return 'building';
  return 'limited';
}

function eligibilityScore(card, profile){
  const score=toNumber(profile.credit_score);
  const income=toNumber(profile.annual_income);
  const feeOk=profile.annual_fee_ok === 'yes';
  const maxFee=toNumber(profile.max_annual_fee);
  let eligible=true;
  const reasons=[];
  if(score < card.min_credit_score){ eligible=false; reasons.push(`Credit score below modeled minimum (${card.min_credit_score}).`); }
  if(income < card.min_income){ eligible=false; reasons.push(`Income below modeled minimum (${dollars(card.min_income)}).`); }
  if(card.annual_fee > 0 && !feeOk){ eligible=false; reasons.push('User does not want an annual fee.'); }
  if(card.annual_fee > maxFee){ eligible=false; reasons.push('Annual fee exceeds user budget.'); }
  const margin=Math.max(0, Math.min(25, (score-card.min_credit_score)/4));
  const incomeMargin=Math.max(0, Math.min(15, (income-card.min_income)/3000));
  return { eligible, score: Number((eligible ? 60 + margin + incomeMargin : Math.max(0, 50 + margin + incomeMargin)).toFixed(1)), reasons };
}

function estimatedValue(card, profile){
  let monthlyRewards=0;
  const increased=new Set(profile.increase_categories || []);
  Object.entries(profile.monthly_spending || {}).forEach(([category, raw])=>{
    const modeled=toNumber(raw) * (increased.has(category) ? 1.2 : 1);
    let best=card.base_rate;
    (categoryAliases[category] || [category]).forEach(alias=>{
      best=Math.max(best, card.multipliers[alias] || card.base_rate);
    });
    monthlyRewards += modeled * best / 100;
  });
  return Number((monthlyRewards * 12 + (card.annual_credits_value || 0) - card.annual_fee).toFixed(2));
}

function currentOfferFit(card, profile){
  const offer=card.current_offer || {};
  if(!offer.name) return {score:0, unlocked_value:0, can_unlock:false, reason:'No tracked offer is attached to this card yet.'};
  const monthlyTotal=Object.values(profile.monthly_spending || {}).reduce((sum,value)=>sum+toNumber(value),0);
  const window=Number(offer.spend_window_months || 3);
  const projectedSpend=monthlyTotal * window + toNumber(profile.upcoming_large_purchase);
  const requiredSpend=toNumber(offer.minimum_spend);
  const canUnlock=requiredSpend === 0 || projectedSpend >= requiredSpend;
  const spendGap=Math.max(0, requiredSpend - projectedSpend);
  let score=45;
  if(offer.status === 'elevated' || offer.status === 'scraped') score += 16;
  if(offer.urgency === 'expiring_soon'){
    score += 12;
    if(['soon','this_month'].includes(profile.apply_timing)) score += 8;
    if(profile.apply_timing === 'researching') score -= 8;
  }
  if(canUnlock) score += 18;
  const userGoals=new Set([...(profile.goals || []), ...(profile.increase_categories || [])]);
  if((offer.tags || []).some(tag=>userGoals.has(tag))) score += 10;
  return {
    score: Math.min(100, score),
    unlocked_value: canUnlock ? toNumber(offer.estimated_value) : 0,
    can_unlock: canUnlock,
    reason: canUnlock ? 'Projected spend can unlock this tracked offer.' : `Projected spend is ${dollars(spendGap)} short of the offer requirement.`
  };
}

function lifestyleScore(card, profile){
  const userGoals=new Set([...(profile.goals || []), ...(profile.increase_categories || [])]);
  let matches=(card.best_for || []).filter(tag=>userGoals.has(tag)).length;
  const topCategories=Object.keys(profile.monthly_spending || {}).sort((a,b)=>toNumber(profile.monthly_spending[b])-toNumber(profile.monthly_spending[a])).slice(0,3);
  topCategories.forEach(category=>{
    if((categoryAliases[category] || [category]).some(alias=>(card.multipliers[alias] || 0) >= 3)) matches += 1;
  });
  return Math.min(100, 45 + matches * 12);
}

function rankCards(cards, profile){
  return cards.map(card=>{
    const eligibility=eligibilityScore(card, profile);
    const netValue=estimatedValue(card, profile);
    const fit=lifestyleScore(card, profile);
    const offerFit=currentOfferFit(card, profile);
    const firstYear=netValue + offerFit.unlocked_value;
    const total=Number(((firstYear/28) + (fit*.42) + (eligibility.score*.28) + (offerFit.score*.30)).toFixed(1));
    return {
      ...card,
      modeled_eligible: eligibility.eligible,
      preapproval_score: eligibility.score,
      eligibility_reasons: eligibility.reasons,
      estimated_annual_value: netValue,
      first_year_optimized_value: Number(firstYear.toFixed(2)),
      lifestyle_score: fit,
      current_offer_fit: offerFit,
      total_score: total,
      credit_band: normalizeCreditBand(profile.credit_score)
    };
  }).sort((a,b)=>(Number(b.modeled_eligible)-Number(a.modeled_eligible)) || b.total_score-a.total_score);
}

function buildSurvey(){
  const spendGrid=document.getElementById('spendGrid');
  const increaseGrid=document.getElementById('increaseGrid');
  const goalGrid=document.getElementById('goalGrid');
  if(!spendGrid) return;
  spendGrid.innerHTML = categories.map(([key,label])=>`<label>${label}<input name="spend_${key}" type="number" min="0" value="0" /></label>`).join('');
  increaseGrid.innerHTML = categories.map(([key,label])=>`<label class="chip"><input type="checkbox" name="increase" value="${key}">${label}</label>`).join('');
  goalGrid.innerHTML = goals.map(([key,label])=>`<label class="chip"><input type="checkbox" name="goals" value="${key}">${label}</label>`).join('');
  document.getElementById('surveyForm').addEventListener('submit', submitSurvey);
}

async function submitSurvey(e){
  e.preventDefault();
  const fd=new FormData(e.target);
  const monthly_spending={};
  categories.forEach(([key])=>{ monthly_spending[key]=Number(fd.get(`spend_${key}`)||0); });
  const profile={
    annual_income:Number(fd.get('annual_income')), credit_score:Number(fd.get('credit_score')),
    utilization:Number(fd.get('utilization')||0), new_cards_24m:Number(fd.get('new_cards_24m')||0),
    missed_payments:fd.get('missed_payments'), annual_fee_ok:fd.get('annual_fee_ok'), max_annual_fee:Number(fd.get('max_annual_fee')||0),
    upcoming_large_purchase:Number(fd.get('upcoming_large_purchase')||0), apply_timing:fd.get('apply_timing'),
    monthly_spending, increase_categories:fd.getAll('increase'), goals:fd.getAll('goals')
  };
  const cards=rankCards(await loadCards(), profile);
  sessionStorage.setItem('perkwise_results', JSON.stringify({profile, cards}));
  window.location.href='results.html';
}

function renderResults(){
  const table=document.querySelector('#resultsTable tbody');
  if(!table) return;
  const data=JSON.parse(sessionStorage.getItem('perkwise_results') || '{}');
  if(!data.cards){ window.location.href='survey.html'; return; }
  const cards=data.cards;
  const eligible=cards.filter(c=>c.modeled_eligible);
  const unlockable=cards.filter(c=>c.current_offer_fit?.can_unlock);
  const checkedDates=cards.map(c=>c.current_offer?.last_checked).filter(Boolean).sort();
  document.getElementById('summary').innerHTML = `
    <div><span>Modeled eligible cards</span><strong>${eligible.length}</strong></div>
    <div><span>Unlockable tracked offers</span><strong>${unlockable.length}</strong></div>
    <div><span>Top first-year value</span><strong>${dollars(Math.max(...cards.map(c=>c.first_year_optimized_value)))}</strong></div>
    <div><span>Your credit band</span><strong>${cards[0]?.credit_band || 'n/a'}</strong></div>
    <div><span>Offer feed checked</span><strong>${checkedDates.at(-1) || 'n/a'}</strong></div>`;
  table.innerHTML=cards.map((c,i)=>`<tr>
    <td>${i+1}</td><td><strong>${c.name}</strong><br><small>${c.issuer}</small></td>
    <td><span class="status ${c.modeled_eligible?'yes':'maybe'}">${c.modeled_eligible?'Modeled eligible':'Review needed'}</span></td>
    <td>${dollars(c.annual_fee)}</td><td>${dollars(c.estimated_annual_value)}</td>
    <td>${dollars(c.first_year_optimized_value)}</td>
    <td><strong>${offerName(c)}</strong><br><small>${offerMeta(c)}</small></td>
    <td>${c.current_offer_fit?.score || 0}/100</td><td>${c.preapproval_score}/100</td></tr>`).join('');
  document.getElementById('details').innerHTML=cards.map(c=>`<article class="detail-card">
    <h3>${c.name}</h3>
    <p>${c.benefits}</p>
    <div class="offer-box">
      <strong>${offerName(c)}</strong>
      <span>${c.current_offer_fit?.reason || 'Offer data pending.'}</span>
      <small>${offerMeta(c)}</small>
      ${c.current_offer?.raw_excerpt ? `<small>Scraped context: ${c.current_offer.raw_excerpt}</small>` : ''}
    </div>
    <p><strong>Why it ranked here:</strong> ${c.modeled_eligible?'It passed the prototype eligibility screen.':(c.eligibility_reasons.join(' ')||'It needs additional review.')} Ongoing estimated value: ${dollars(c.estimated_annual_value)}. First-year optimized value: ${dollars(c.first_year_optimized_value)}.</p>
    <a class="source" href="${c.source}" target="_blank" rel="noreferrer">Verify issuer terms</a>
  </article>`).join('');
}

buildSurvey();
renderResults();
