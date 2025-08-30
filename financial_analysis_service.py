"""
Comprehensive Financial Analysis Service for SBA and MCA Lending
Implements sophisticated financial intelligence for underwriting decisions
"""

import re
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
import openai
import os
from statistics import mean, median
from gemini_service import gemini_processor

# Import Google Cloud services for enterprise analytics
from bigquery_service import bigquery_service
from cloud_monitoring_service import cloud_monitoring_service
from pubsub_service import pubsub_service

logger = logging.getLogger(__name__)

class LendingType(Enum):
    """Types of lending analysis"""
    SBA = "sba"
    MCA = "mca"
    TRADITIONAL = "traditional"
    UNKNOWN = "unknown"

class TransactionType(Enum):
    """Classification of transaction types"""
    TRUE_REVENUE = "true_revenue"
    LOAN_PROCEEDS = "loan_proceeds"
    OWNER_INJECTION = "owner_injection"
    INTER_ACCOUNT_TRANSFER = "inter_account_transfer"
    REFUND_CHARGEBACK = "refund_chargeback"
    MCA_REPAYMENT = "mca_repayment"
    LOAN_REPAYMENT = "loan_repayment"
    OPERATIONAL_EXPENSE = "operational_expense"
    UNKNOWN = "unknown"

class RiskLevel(Enum):
    """Risk assessment levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

@dataclass
class TransactionPattern:
    """Represents a detected transaction pattern"""
    transaction_type: TransactionType
    frequency: str  # daily, weekly, monthly, irregular
    amount_range: Tuple[float, float]
    description_patterns: List[str]
    confidence: float
    total_amount: float
    count: int
    red_flags: List[str]

@dataclass
class RevenueAnalysis:
    """Analysis of true vs non-revenue transactions"""
    total_deposits: float
    true_revenue: float
    non_revenue_deposits: float
    revenue_percentage: float
    monthly_true_revenue: float
    revenue_consistency_score: float
    red_flags: List[str]
    revenue_sources: Dict[str, float]

@dataclass
class CashAdvanceDetection:
    """Detection of existing cash advances (stacking)"""
    detected_mcas: List[Dict[str, Any]]
    total_daily_remittance: float
    stacking_risk: RiskLevel
    debt_capacity_utilization: float
    repayment_burden_percentage: float
    red_flags: List[str]

@dataclass
class FinancialHealthMetrics:
    """Comprehensive financial health assessment"""
    average_daily_balance: float
    nsf_incidents: int
    deposit_consistency_score: float
    withdrawal_pattern_score: float
    liquidity_ratio: float
    debt_service_coverage_ratio: Optional[float]
    overall_risk_score: float
    risk_level: RiskLevel

@dataclass
class FinancialAnalysisResult:
    """Complete financial analysis result"""
    lending_type_recommendation: LendingType
    revenue_analysis: RevenueAnalysis
    cash_advance_detection: CashAdvanceDetection
    financial_health: FinancialHealthMetrics
    transaction_patterns: List[TransactionPattern]
    underwriting_recommendation: str
    confidence_score: float
    detailed_findings: List[str]
    red_flags: List[str]

class FinancialAnalysisService:
    """
    Comprehensive financial analysis service implementing SBA and MCA lending logic
    Provides sophisticated analysis for underwriting decisions
    """
    
    def __init__(self):
        self.openai_client = openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        self._load_financial_patterns()
    
    def _load_financial_patterns(self):
        """Load financial transaction patterns and red flag indicators"""
        
        # MCA Provider Patterns for Stacking Detection
        self.mca_provider_patterns = [
            r'(?i)rapid.*advance', r'(?i)merchant.*cash', r'(?i)business.*capital',
            r'(?i)funding.*circle', r'(?i)kabbage', r'(?i)ondeck', r'(?i)square.*capital',
            r'(?i)paypal.*advance', r'(?i)amazon.*lending', r'(?i)loan.*me',
            r'(?i)fundera', r'(?i)lendio', r'(?i)nav.*business', r'(?i)credibly',
            r'(?i)bluevine', r'(?i)forward.*financing', r'(?i)fora.*financial',
            r'(?i)yellowstone.*capital', r'(?i)capify', r'(?i)liberty.*sbf',
            r'(?i)everyday.*funding', r'(?i)pearl.*capital', r'(?i)direct.*lending'
        ]
        
        # True Revenue Indicators
        self.revenue_indicators = [
            r'(?i)credit.*card.*processing', r'(?i)square.*inc', r'(?i)stripe',
            r'(?i)paypal.*payment', r'(?i)pos.*payment', r'(?i)merchant.*services',
            r'(?i)sales.*deposit', r'(?i)daily.*sales', r'(?i)retail.*sales',
            r'(?i)service.*revenue', r'(?i)invoice.*payment', r'(?i)customer.*payment'
        ]
        
        # Non-Revenue Patterns
        self.non_revenue_patterns = [
            r'(?i)loan.*deposit', r'(?i)line.*of.*credit', r'(?i)capital.*injection',
            r'(?i)owner.*deposit', r'(?i)transfer.*from', r'(?i)inter.*account',
            r'(?i)advance.*deposit', r'(?i)funding.*deposit', r'(?i)personal.*deposit',
            r'(?i)tax.*refund', r'(?i)insurance.*claim', r'(?i)grant.*deposit'
        ]
        
        # NSF and Financial Distress Patterns
        self.distress_patterns = [
            r'(?i)nsf', r'(?i)insufficient.*funds', r'(?i)overdraft',
            r'(?i)returned.*check', r'(?i)account.*overdrawn', r'(?i)fee.*nsf'
        ]

    def analyze_financial_document(self, text: str, document_type: str = "bank_statement") -> FinancialAnalysisResult:
        """
        Perform comprehensive financial analysis on document text
        Enhanced with Gemini AI for superior accuracy and speed
        """
        try:
            logger.info("Starting Gemini-enhanced financial analysis")
            
            # First, use Gemini for enhanced document structure analysis
            gemini_analysis = gemini_processor.analyze_financial_document_structure(text)
            
            # Extract and analyze transactions (enhanced with Gemini insights)
            transactions = self._extract_transactions(text)
            
            # Determine optimal lending type
            lending_type = self._determine_lending_type(transactions, text)
            
            # Analyze revenue patterns
            revenue_analysis = self._analyze_revenue_patterns(transactions)
            
            # Detect cash advance stacking
            cash_advance_detection = self._detect_cash_advances(transactions, text)
            
            # Calculate financial health metrics
            financial_health = self._calculate_financial_health(transactions)
            
            # Identify transaction patterns
            transaction_patterns = self._identify_transaction_patterns(transactions)
            
            # Generate underwriting recommendation
            recommendation = self._generate_underwriting_recommendation(
                lending_type, revenue_analysis, cash_advance_detection, financial_health
            )
            
            # Calculate overall confidence
            confidence = self._calculate_confidence_score(
                revenue_analysis, cash_advance_detection, financial_health
            )
            
            # Compile detailed findings
            findings = self._compile_detailed_findings(
                revenue_analysis, cash_advance_detection, financial_health, transaction_patterns
            )
            
            # Aggregate all red flags
            all_red_flags = list(set(
                revenue_analysis.red_flags + 
                cash_advance_detection.red_flags + 
                [flag for pattern in transaction_patterns for flag in pattern.red_flags]
            ))
            
            result = FinancialAnalysisResult(
                lending_type_recommendation=lending_type,
                revenue_analysis=revenue_analysis,
                cash_advance_detection=cash_advance_detection,
                financial_health=financial_health,
                transaction_patterns=transaction_patterns,
                underwriting_recommendation=recommendation,
                confidence_score=confidence,
                detailed_findings=findings,
                red_flags=all_red_flags
            )
            
            # Store financial analysis results and transactions in BigQuery
            if hasattr(self, '_current_user_id') and hasattr(self, '_current_document_id'):
                try:
                    # Store comprehensive financial insights
                    insights_data = {
                        "total_documents": 1,
                        "total_transactions": len(transactions),
                        "net_cash_flow": revenue_analysis.total_deposits - sum(abs(t['amount']) for t in transactions if t['amount'] < 0),
                        "risk_score": financial_health.overall_risk_score,
                        "cash_flow_volatility": self._calculate_volatility(transactions),
                        "negative_cash_flow_days": 0,  # Will be calculated from transaction patterns
                        "analysis_period_days": 30  # Assume 30-day analysis period
                    }
                    
                    # Store financial insights
                    bigquery_service.store_financial_transactions(
                        document_id=self._current_document_id,
                        user_id=self._current_user_id,
                        transactions=transactions
                    )
                    
                    # Log financial analysis for compliance
                    cloud_monitoring_service.log_financial_analysis(
                        user_id=self._current_user_id,
                        analysis_results=insights_data,
                        severity="INFO" if financial_health.overall_risk_score < 0.7 else "WARNING"
                    )
                    
                    # Publish financial alerts if high risk detected
                    if financial_health.overall_risk_score > 0.8:
                        pubsub_service.publish_financial_alert(
                            user_id=self._current_user_id,
                            alert_type="high_risk_detected",
                            alert_data={
                                "risk_score": financial_health.overall_risk_score,
                                "risk_level": financial_health.risk_level.value,
                                "red_flags": all_red_flags,
                                "severity": "high"
                            }
                        )
                    
                    logger.info(f"✅ Financial analysis data stored in enterprise systems")
                    
                except Exception as e:
                    logger.error(f"❌ Failed to store financial analysis data: {e}")
            
            logger.info(f"Financial analysis completed with {confidence:.2f} confidence")
            return result
            
        except Exception as e:
            logger.error(f"Financial analysis failed: {e}")
            return self._create_fallback_result()

    def _extract_transactions(self, text: str) -> List[Dict[str, Any]]:
        """Extract and parse financial transactions from bank statement text"""
        transactions = []
        
        # Advanced transaction extraction patterns
        transaction_patterns = [
            # Date Amount Description pattern
            r'(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})\s+([+-]?\$?[\d,]+\.?\d*)\s+(.+?)(?=\n|\r|$)',
            # Amount Description Date pattern
            r'([+-]?\$?[\d,]+\.?\d*)\s+(.+?)\s+(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})',
            # Complex bank statement formats
            r'(\d{1,2}[\/\-]\d{1,2})\s+([+-]?\$?[\d,]+\.?\d*)\s+([+-]?\$?[\d,]+\.?\d*)\s+(.+?)(?=\n|\r|$)'
        ]
        
        for pattern in transaction_patterns:
            matches = re.findall(pattern, text, re.MULTILINE | re.IGNORECASE)
            for match in matches:
                try:
                    if len(match) >= 3:
                        date_str = match[0] if '/' in match[0] or '-' in match[0] else match[2]
                        amount_str = match[1] if '$' in match[1] or match[1].replace(',', '').replace('.', '').isdigit() else match[0]
                        description = match[2] if len(match) > 2 else "Unknown"
                        
                        # Clean and parse amount
                        amount = self._parse_amount(amount_str)
                        if amount != 0:
                            transactions.append({
                                'date': date_str,
                                'amount': amount,
                                'description': description.strip(),
                                'type': self._classify_transaction(description, amount)
                            })
                except:
                    continue
        
        # Also use AI-powered extraction for complex formats
        ai_transactions = self._ai_extract_transactions(text)
        transactions.extend(ai_transactions)
        
        # Remove duplicates and sort by amount
        seen = set()
        unique_transactions = []
        for txn in transactions:
            key = (txn['amount'], txn['description'][:50])
            if key not in seen:
                seen.add(key)
                unique_transactions.append(txn)
        
        return sorted(unique_transactions, key=lambda x: abs(x['amount']), reverse=True)

    def _ai_extract_transactions(self, text: str) -> List[Dict[str, Any]]:
        """Use AI to extract transactions from complex bank statement formats"""
        try:
            prompt = f"""
            Analyze this bank statement text and extract ALL financial transactions with high precision.
            Focus on identifying deposits, withdrawals, and transfers with exact amounts and descriptions.
            
            Return a JSON array of transactions in this format:
            [
                {{
                    "date": "MM/DD/YYYY",
                    "amount": 1234.56,
                    "description": "Exact transaction description",
                    "transaction_type": "deposit/withdrawal/transfer",
                    "confidence": 0.95
                }}
            ]
            
            CRITICAL: Extract the actual amounts and descriptions exactly as they appear.
            Positive amounts for deposits, negative for withdrawals.
            
            Bank statement text (analyze first 8000 characters):
            {text[:8000]}
            """
            
            response = self.openai_client.chat.completions.create(
                model="gpt-5",  # the newest OpenAI model is "gpt-5" which was released August 7, 2025. do not change this unless explicitly requested by the user
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a financial data extraction expert. Extract transaction data with absolute precision."
                    },
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"},
                max_completion_tokens=3000,
                temperature=1
            )
            
            content = response.choices[0].message.content
            if not content:
                return []
            result = json.loads(content)
            transactions = result.get('transactions', []) if isinstance(result, dict) else result
            
            processed_transactions = []
            for txn in transactions:
                if txn.get('confidence', 0) > 0.7:  # Only high-confidence extractions
                    processed_transactions.append({
                        'date': txn.get('date', ''),
                        'amount': float(txn.get('amount', 0)),
                        'description': txn.get('description', ''),
                        'type': self._classify_transaction(txn.get('description', ''), txn.get('amount', 0))
                    })
            
            return processed_transactions
            
        except Exception as e:
            logger.warning(f"AI transaction extraction failed: {e}")
            return []

    def _parse_amount(self, amount_str: str) -> float:
        """Parse monetary amount from string"""
        try:
            # Remove currency symbols and spaces
            cleaned = re.sub(r'[\$,\s]', '', amount_str)
            
            # Handle negative amounts
            is_negative = '-' in cleaned or '(' in amount_str
            
            # Extract numeric value
            numeric = re.search(r'(\d+\.?\d*)', cleaned)
            if numeric:
                amount = float(numeric.group(1))
                return -amount if is_negative else amount
            return 0.0
        except:
            return 0.0

    def _classify_transaction(self, description: str, amount: float) -> TransactionType:
        """Classify transaction type based on description and amount"""
        desc_lower = description.lower()
        
        # True Revenue Patterns
        for pattern in self.revenue_indicators:
            if re.search(pattern, desc_lower):
                return TransactionType.TRUE_REVENUE
        
        # MCA Repayment Detection
        for pattern in self.mca_provider_patterns:
            if re.search(pattern, desc_lower):
                return TransactionType.MCA_REPAYMENT
        
        # Non-Revenue Patterns
        for pattern in self.non_revenue_patterns:
            if re.search(pattern, desc_lower):
                if 'owner' in desc_lower or 'personal' in desc_lower:
                    return TransactionType.OWNER_INJECTION
                elif 'transfer' in desc_lower:
                    return TransactionType.INTER_ACCOUNT_TRANSFER
                else:
                    return TransactionType.LOAN_PROCEEDS
        
        # Analyze amount patterns
        if amount > 0:  # Deposits
            if amount > 10000 and ('deposit' in desc_lower or 'funding' in desc_lower):
                return TransactionType.LOAN_PROCEEDS
            elif amount < 5000 and any(word in desc_lower for word in ['sale', 'payment', 'invoice']):
                return TransactionType.TRUE_REVENUE
        else:  # Withdrawals
            if abs(amount) > 1000 and any(word in desc_lower for word in ['loan', 'advance']):
                return TransactionType.MCA_REPAYMENT
        
        return TransactionType.UNKNOWN

    def _determine_lending_type(self, transactions: List[Dict], text: str) -> LendingType:
        """Determine optimal lending type based on business characteristics"""
        
        # Analyze transaction patterns
        total_transactions = len(transactions)
        if total_transactions == 0:
            return LendingType.UNKNOWN
        
        deposits = [t for t in transactions if t['amount'] > 0]
        daily_deposits = len([t for t in deposits if 'daily' in t.get('description', '').lower()])
        credit_card_processing = len([t for t in deposits if any(indicator in t.get('description', '').lower() 
                                     for indicator in ['square', 'stripe', 'paypal', 'credit card'])])
        
        # MCA indicators
        mca_score = 0
        if daily_deposits > 10:  # Frequent daily transactions
            mca_score += 30
        if credit_card_processing > 5:  # Heavy credit card processing
            mca_score += 40
        if total_transactions > 100:  # High transaction volume
            mca_score += 20
        
        # SBA indicators  
        sba_score = 0
        large_deposits = len([t for t in deposits if t['amount'] > 5000])
        if large_deposits > 3:  # Fewer, larger transactions
            sba_score += 30
        if any('payroll' in t.get('description', '').lower() for t in transactions):
            sba_score += 20
        if any('rent' in t.get('description', '').lower() for t in transactions):
            sba_score += 15
        
        # Determine recommendation
        if mca_score > sba_score and mca_score > 50:
            return LendingType.MCA
        elif sba_score > 40:
            return LendingType.SBA
        else:
            return LendingType.TRADITIONAL

    def _analyze_revenue_patterns(self, transactions: List[Dict]) -> RevenueAnalysis:
        """Analyze true revenue vs non-revenue deposits"""
        
        deposits = [t for t in transactions if t['amount'] > 0]
        total_deposits = sum(t['amount'] for t in deposits)
        
        # Categorize deposits
        true_revenue = sum(t['amount'] for t in deposits if t['type'] == TransactionType.TRUE_REVENUE)
        non_revenue = sum(t['amount'] for t in deposits if t['type'] in [
            TransactionType.LOAN_PROCEEDS, 
            TransactionType.OWNER_INJECTION, 
            TransactionType.INTER_ACCOUNT_TRANSFER
        ])
        
        # Calculate revenue percentage
        revenue_percentage = (true_revenue / total_deposits * 100) if total_deposits > 0 else 0
        
        # Estimate monthly true revenue (assuming 30-day period)
        monthly_revenue = true_revenue
        
        # Calculate revenue consistency (coefficient of variation)
        revenue_deposits = [t['amount'] for t in deposits if t['type'] == TransactionType.TRUE_REVENUE]
        consistency_score = 0.0
        if len(revenue_deposits) > 1:
            revenue_mean = mean(revenue_deposits)
            revenue_std = (sum((x - revenue_mean) ** 2 for x in revenue_deposits) / len(revenue_deposits)) ** 0.5
            cv = revenue_std / revenue_mean if revenue_mean > 0 else 1
            consistency_score = max(0, 1 - cv)  # Lower CV = higher consistency
        
        # Identify revenue sources
        revenue_sources = {}
        for t in deposits:
            if t['type'] == TransactionType.TRUE_REVENUE:
                source = "Credit Card Processing" if any(cc in t.get('description', '').lower() 
                                                       for cc in ['square', 'stripe', 'paypal']) else "Other Sales"
                revenue_sources[source] = revenue_sources.get(source, 0) + t['amount']
        
        # Red flags
        red_flags = []
        if revenue_percentage < 60:
            red_flags.append(f"Low true revenue percentage: {revenue_percentage:.1f}%")
        if non_revenue > true_revenue:
            red_flags.append("Non-revenue deposits exceed true revenue")
        if consistency_score < 0.3:
            red_flags.append("Inconsistent revenue patterns detected")
        if len(revenue_deposits) < 5:
            red_flags.append("Insufficient revenue transaction history")
        
        return RevenueAnalysis(
            total_deposits=total_deposits,
            true_revenue=true_revenue,
            non_revenue_deposits=non_revenue,
            revenue_percentage=revenue_percentage,
            monthly_true_revenue=monthly_revenue,
            revenue_consistency_score=consistency_score,
            red_flags=red_flags,
            revenue_sources=revenue_sources
        )

    def _detect_cash_advances(self, transactions: List[Dict], text: str) -> CashAdvanceDetection:
        """Detect existing cash advances and stacking patterns"""
        
        # Find MCA repayments
        mca_repayments = [t for t in transactions if t['type'] == TransactionType.MCA_REPAYMENT]
        
        # Group by likely MCA provider
        detected_mcas = []
        providers = {}
        
        for payment in mca_repayments:
            # Try to identify provider from description
            desc = payment.get('description', '').lower()
            provider = "Unknown MCA Provider"
            
            for pattern in self.mca_provider_patterns:
                match = re.search(pattern, desc)
                if match:
                    provider = match.group(0).title()
                    break
            
            if provider not in providers:
                providers[provider] = []
            providers[provider].append(payment)
        
        # Analyze each detected MCA
        total_daily_remittance = 0
        for provider, payments in providers.items():
            if len(payments) >= 3:  # Minimum pattern for MCA detection
                avg_amount = mean([abs(p['amount']) for p in payments])
                frequency = len(payments)
                
                detected_mcas.append({
                    'provider': provider,
                    'average_payment': avg_amount,
                    'frequency': frequency,
                    'total_amount': sum(abs(p['amount']) for p in payments),
                    'estimated_daily_rate': avg_amount if frequency > 20 else avg_amount / 7
                })
                
                # Estimate daily remittance
                if frequency > 20:  # Daily payments
                    total_daily_remittance += avg_amount
                else:  # Weekly payments
                    total_daily_remittance += avg_amount / 7
        
        # Calculate stacking risk
        stacking_count = len(detected_mcas)
        if stacking_count == 0:
            stacking_risk = RiskLevel.LOW
        elif stacking_count == 1:
            stacking_risk = RiskLevel.LOW
        elif stacking_count == 2:
            stacking_risk = RiskLevel.MEDIUM
        else:
            stacking_risk = RiskLevel.HIGH
        
        # Calculate debt capacity utilization
        total_deposits = sum(t['amount'] for t in transactions if t['amount'] > 0)
        daily_deposits = total_deposits / 30 if total_deposits > 0 else 0  # Assume 30-day period
        
        debt_utilization = (total_daily_remittance / daily_deposits * 100) if daily_deposits > 0 else 0
        
        # Red flags
        red_flags = []
        if stacking_count > 1:
            red_flags.append(f"Multiple MCA stacking detected: {stacking_count} providers")
        if debt_utilization > 30:
            red_flags.append(f"High debt capacity utilization: {debt_utilization:.1f}%")
        if total_daily_remittance > daily_deposits * 0.5:
            red_flags.append("Daily remittance exceeds 50% of daily deposits")
        
        return CashAdvanceDetection(
            detected_mcas=detected_mcas,
            total_daily_remittance=total_daily_remittance,
            stacking_risk=stacking_risk,
            debt_capacity_utilization=debt_utilization,
            repayment_burden_percentage=debt_utilization,
            red_flags=red_flags
        )

    def _calculate_financial_health(self, transactions: List[Dict]) -> FinancialHealthMetrics:
        """Calculate comprehensive financial health metrics"""
        
        # Calculate average daily balance (simplified)
        deposits = sum(t['amount'] for t in transactions if t['amount'] > 0)
        withdrawals = sum(abs(t['amount']) for t in transactions if t['amount'] < 0)
        net_flow = deposits - withdrawals
        avg_daily_balance = max(0, net_flow / 30)  # Assume 30-day period
        
        # Count NSF incidents
        nsf_incidents = len([t for t in transactions if any(pattern in t.get('description', '').lower() 
                           for pattern in ['nsf', 'insufficient', 'overdraft', 'returned'])])
        
        # Deposit consistency score
        deposit_amounts = [t['amount'] for t in transactions if t['amount'] > 0]
        if len(deposit_amounts) > 1:
            deposit_mean = mean(deposit_amounts)
            deposit_cv = (sum((x - deposit_mean) ** 2 for x in deposit_amounts) / len(deposit_amounts)) ** 0.5 / deposit_mean
            deposit_consistency = max(0, 1 - deposit_cv)
        else:
            deposit_consistency = 0.0
        
        # Withdrawal pattern analysis
        withdrawal_amounts = [abs(t['amount']) for t in transactions if t['amount'] < 0]
        if len(withdrawal_amounts) > 1:
            withdrawal_mean = mean(withdrawal_amounts)
            large_withdrawals = len([w for w in withdrawal_amounts if w > withdrawal_mean * 2])
            withdrawal_score = max(0, 1 - (large_withdrawals / len(withdrawal_amounts)))
        else:
            withdrawal_score = 1.0
        
        # Liquidity ratio (simplified)
        total_deposits = sum(deposit_amounts) if deposit_amounts else 0
        total_withdrawals = sum(withdrawal_amounts) if withdrawal_amounts else 0
        liquidity_ratio = total_deposits / total_withdrawals if total_withdrawals > 0 else 1.0
        
        # Overall risk score calculation
        risk_factors = [
            (nsf_incidents > 3, 20),  # High NSF incidents
            (deposit_consistency < 0.3, 15),  # Inconsistent deposits
            (withdrawal_score < 0.5, 10),  # Irregular withdrawals
            (liquidity_ratio < 1.1, 25),  # Poor liquidity
            (avg_daily_balance < 1000, 15)  # Low average balance
        ]
        
        risk_score = sum(weight for condition, weight in risk_factors if condition)
        overall_risk = min(100, risk_score)
        
        # Determine risk level
        if overall_risk < 25:
            risk_level = RiskLevel.LOW
        elif overall_risk < 50:
            risk_level = RiskLevel.MEDIUM
        elif overall_risk < 75:
            risk_level = RiskLevel.HIGH
        else:
            risk_level = RiskLevel.CRITICAL
        
        return FinancialHealthMetrics(
            average_daily_balance=avg_daily_balance,
            nsf_incidents=nsf_incidents,
            deposit_consistency_score=deposit_consistency,
            withdrawal_pattern_score=withdrawal_score,
            liquidity_ratio=liquidity_ratio,
            debt_service_coverage_ratio=None,  # Would need more detailed P&L data
            overall_risk_score=overall_risk,
            risk_level=risk_level
        )

    def _identify_transaction_patterns(self, transactions: List[Dict]) -> List[TransactionPattern]:
        """Identify recurring transaction patterns"""
        
        patterns = []
        
        # Group transactions by type
        by_type = {}
        for txn in transactions:
            txn_type = txn['type']
            if txn_type not in by_type:
                by_type[txn_type] = []
            by_type[txn_type].append(txn)
        
        # Analyze each type
        for txn_type, txns in by_type.items():
            if len(txns) < 2:
                continue
            
            amounts = [abs(t['amount']) for t in txns]
            descriptions = [t.get('description', '') for t in txns]
            
            # Determine frequency pattern
            if len(txns) > 20:
                frequency = "daily"
            elif len(txns) > 8:
                frequency = "weekly"
            elif len(txns) > 3:
                frequency = "monthly"
            else:
                frequency = "irregular"
            
            # Calculate confidence based on consistency
            amount_cv = (sum((x - mean(amounts)) ** 2 for x in amounts) / len(amounts)) ** 0.5 / mean(amounts) if amounts else 1
            confidence = max(0.1, 1 - amount_cv)
            
            # Identify red flags for this pattern
            pattern_red_flags = []
            if txn_type == TransactionType.MCA_REPAYMENT and len(txns) > 15:
                pattern_red_flags.append("High frequency MCA repayments detected")
            if txn_type == TransactionType.OWNER_INJECTION and sum(amounts) > mean(amounts) * 10:
                pattern_red_flags.append("Excessive owner capital injections")
            if txn_type == TransactionType.TRUE_REVENUE and confidence < 0.3:
                pattern_red_flags.append("Inconsistent revenue patterns")
            
            patterns.append(TransactionPattern(
                transaction_type=txn_type,
                frequency=frequency,
                amount_range=(min(amounts), max(amounts)),
                description_patterns=list(set(descriptions)),
                confidence=confidence,
                total_amount=sum(amounts),
                count=len(txns),
                red_flags=pattern_red_flags
            ))
        
        return sorted(patterns, key=lambda x: x.total_amount, reverse=True)

    def _generate_underwriting_recommendation(self, lending_type: LendingType, 
                                            revenue_analysis: RevenueAnalysis,
                                            cash_advance_detection: CashAdvanceDetection,
                                            financial_health: FinancialHealthMetrics) -> str:
        """Generate comprehensive underwriting recommendation"""
        
        recommendations = []
        
        # Overall risk assessment
        risk_factors = len(revenue_analysis.red_flags) + len(cash_advance_detection.red_flags)
        
        if financial_health.risk_level == RiskLevel.CRITICAL or risk_factors > 5:
            return "DECLINE: Critical risk factors identified. Multiple red flags in financial analysis."
        
        elif financial_health.risk_level == RiskLevel.HIGH or risk_factors > 3:
            recommendations.append("CONDITIONAL APPROVAL: High risk identified.")
            recommendations.append("Require additional documentation and reduced loan amount.")
            
        elif financial_health.risk_level == RiskLevel.MEDIUM or risk_factors > 1:
            recommendations.append("CONDITIONAL APPROVAL: Moderate risk profile.")
            recommendations.append("Standard terms with enhanced monitoring.")
            
        else:
            recommendations.append("APPROVE: Low risk profile meets underwriting standards.")
        
        # Lending type specific recommendations
        if lending_type == LendingType.MCA:
            if revenue_analysis.revenue_consistency_score > 0.7:
                recommendations.append("Strong daily cash flow supports MCA structure.")
            else:
                recommendations.append("Revenue inconsistency may impact daily remittance capability.")
                
        elif lending_type == LendingType.SBA:
            if financial_health.liquidity_ratio > 1.3:
                recommendations.append("Strong liquidity supports SBA loan repayment capacity.")
            else:
                recommendations.append("Liquidity concerns require additional cash flow analysis.")
        
        # Stacking concerns
        if len(cash_advance_detection.detected_mcas) > 1:
            recommendations.append("CAUTION: Multiple MCA stacking detected - high default risk.")
        
        return " ".join(recommendations)

    def _calculate_confidence_score(self, revenue_analysis: RevenueAnalysis,
                                   cash_advance_detection: CashAdvanceDetection,
                                   financial_health: FinancialHealthMetrics) -> float:
        """Calculate overall confidence in the analysis"""
        
        confidence_factors = []
        
        # Revenue analysis confidence
        if revenue_analysis.revenue_percentage > 70:
            confidence_factors.append(0.9)
        elif revenue_analysis.revenue_percentage > 50:
            confidence_factors.append(0.7)
        else:
            confidence_factors.append(0.4)
        
        # Financial health confidence
        if financial_health.nsf_incidents == 0:
            confidence_factors.append(0.9)
        elif financial_health.nsf_incidents < 3:
            confidence_factors.append(0.6)
        else:
            confidence_factors.append(0.3)
        
        # Transaction volume confidence
        if len(revenue_analysis.revenue_sources) > 0:
            confidence_factors.append(0.8)
        else:
            confidence_factors.append(0.4)
        
        return mean(confidence_factors) if confidence_factors else 0.5

    def _compile_detailed_findings(self, revenue_analysis: RevenueAnalysis,
                                  cash_advance_detection: CashAdvanceDetection,
                                  financial_health: FinancialHealthMetrics,
                                  transaction_patterns: List[TransactionPattern]) -> List[str]:
        """Compile detailed analysis findings"""
        
        findings = []
        
        # Revenue findings
        findings.append(f"True revenue represents {revenue_analysis.revenue_percentage:.1f}% of total deposits")
        findings.append(f"Monthly true revenue estimated at ${revenue_analysis.monthly_true_revenue:,.2f}")
        
        if revenue_analysis.revenue_consistency_score > 0.7:
            findings.append("Revenue patterns show strong consistency")
        else:
            findings.append("Revenue patterns show concerning variability")
        
        # Cash advance findings
        if len(cash_advance_detection.detected_mcas) > 0:
            findings.append(f"Detected {len(cash_advance_detection.detected_mcas)} existing MCA relationships")
            findings.append(f"Total daily remittance burden: ${cash_advance_detection.total_daily_remittance:.2f}")
        else:
            findings.append("No existing cash advance obligations detected")
        
        # Financial health findings
        findings.append(f"Average daily balance: ${financial_health.average_daily_balance:,.2f}")
        findings.append(f"NSF incidents: {financial_health.nsf_incidents}")
        findings.append(f"Overall risk level: {financial_health.risk_level.value.upper()}")
        
        # Pattern findings
        for pattern in transaction_patterns[:3]:  # Top 3 patterns
            findings.append(f"{pattern.transaction_type.value.replace('_', ' ').title()}: {pattern.count} transactions, ${pattern.total_amount:,.2f} total")
        
        return findings

    def _calculate_volatility(self, transactions: List[Dict]) -> float:
        """Calculate cash flow volatility from transaction patterns"""
        try:
            daily_flows = {}
            for txn in transactions:
                date = txn.get('date', '')
                amount = txn.get('amount', 0)
                
                if date and amount:
                    if date not in daily_flows:
                        daily_flows[date] = 0
                    daily_flows[date] += amount
            
            if len(daily_flows) < 2:
                return 0.0
            
            flows = list(daily_flows.values())
            flow_mean = mean(flows)
            variance = sum((x - flow_mean) ** 2 for x in flows) / len(flows)
            return variance ** 0.5
            
        except Exception as e:
            logger.error(f"Volatility calculation failed: {e}")
            return 0.0
    
    def set_context(self, user_id: str, document_id: str):
        """Set user and document context for analytics storage"""
        self._current_user_id = user_id
        self._current_document_id = document_id
    
    def _create_fallback_result(self) -> FinancialAnalysisResult:
        """Create fallback result when analysis fails"""
        return FinancialAnalysisResult(
            lending_type_recommendation=LendingType.UNKNOWN,
            revenue_analysis=RevenueAnalysis(
                total_deposits=0.0,
                true_revenue=0.0,
                non_revenue_deposits=0.0,
                revenue_percentage=0.0,
                monthly_true_revenue=0.0,
                revenue_consistency_score=0.0,
                red_flags=["Analysis failed - insufficient data"],
                revenue_sources={}
            ),
            cash_advance_detection=CashAdvanceDetection(
                detected_mcas=[],
                total_daily_remittance=0.0,
                stacking_risk=RiskLevel.MEDIUM,
                debt_capacity_utilization=0.0,
                repayment_burden_percentage=0.0,
                red_flags=["Unable to analyze cash advance patterns"]
            ),
            financial_health=FinancialHealthMetrics(
                average_daily_balance=0.0,
                nsf_incidents=0,
                deposit_consistency_score=0.0,
                withdrawal_pattern_score=0.0,
                liquidity_ratio=0.0,
                debt_service_coverage_ratio=None,
                overall_risk_score=50.0,
                risk_level=RiskLevel.MEDIUM
            ),
            transaction_patterns=[],
            underwriting_recommendation="MANUAL REVIEW: Analysis incomplete",
            confidence_score=0.0,
            detailed_findings=["Comprehensive analysis could not be completed"],
            red_flags=["Manual review required"]
        )

    def generate_financial_summary_report(self, analysis_result: FinancialAnalysisResult) -> str:
        """Generate executive summary report for underwriters"""
        
        report = f"""
        FINANCIAL ANALYSIS EXECUTIVE SUMMARY
        ====================================
        
        OVERALL RECOMMENDATION: {analysis_result.underwriting_recommendation}
        CONFIDENCE LEVEL: {analysis_result.confidence_score:.1%}
        OPTIMAL LENDING TYPE: {analysis_result.lending_type_recommendation.value.upper()}
        
        REVENUE ANALYSIS
        ----------------
        • True Revenue: ${analysis_result.revenue_analysis.true_revenue:,.2f} ({analysis_result.revenue_analysis.revenue_percentage:.1f}% of deposits)
        • Monthly Revenue: ${analysis_result.revenue_analysis.monthly_true_revenue:,.2f}
        • Revenue Consistency: {analysis_result.revenue_analysis.revenue_consistency_score:.1%}
        
        CASH ADVANCE ANALYSIS
        --------------------
        • Existing MCAs: {len(analysis_result.cash_advance_detection.detected_mcas)}
        • Daily Remittance: ${analysis_result.cash_advance_detection.total_daily_remittance:.2f}
        • Stacking Risk: {analysis_result.cash_advance_detection.stacking_risk.value.upper()}
        
        FINANCIAL HEALTH
        ---------------
        • Average Daily Balance: ${analysis_result.financial_health.average_daily_balance:,.2f}
        • NSF Incidents: {analysis_result.financial_health.nsf_incidents}
        • Risk Level: {analysis_result.financial_health.risk_level.value.upper()}
        
        RED FLAGS ({len(analysis_result.red_flags)})
        {chr(10).join('• ' + flag for flag in analysis_result.red_flags[:5])}
        
        KEY FINDINGS
        -----------
        {chr(10).join('• ' + finding for finding in analysis_result.detailed_findings[:5])}
        """
        
        return report.strip()