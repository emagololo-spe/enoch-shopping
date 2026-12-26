from django.urls import path

from .views import (
    DivisionListView, ExpenseCategoryListView, BudgetListCreateView, FinanceOperationsQueueView, SellerPayoutReviewView, SellerPayoutSettleView,
    BudgetApproveView, ExpenseListCreateView, ExpenseReviewView,
    ExpenseSettleView, FinanceAuditEventListView, GroupFinanceDashboardView,
    IncomeRecordListCreateView, IncomeRecordReviewView, AssetRecordListCreateView, AssetEventListCreateView, AssetEventReviewView,
    LedgerAccountListCreateView, JournalEntryListCreateView, JournalEntryPostView, LedgerTrialBalanceView, LedgerReconciliationView, LedgerProfitAndLossView, LedgerBalanceSheetView, AccountingPeriodListCreateView, AccountingPeriodCloseView,
)

urlpatterns = [
    path("operations/queues/", FinanceOperationsQueueView.as_view(), name="group-finance-operations-queues"),
    path("seller-payouts/<int:pk>/review/", SellerPayoutReviewView.as_view(), name="group-finance-seller-payout-review"),
    path("seller-payouts/<int:pk>/settle/", SellerPayoutSettleView.as_view(), name="group-finance-seller-payout-settle"),
    path("dashboard/", GroupFinanceDashboardView.as_view(), name="group-finance-dashboard"),
    path("divisions/", DivisionListView.as_view(), name="group-finance-divisions"),
    path("categories/", ExpenseCategoryListView.as_view(), name="group-finance-categories"),
    path("budgets/", BudgetListCreateView.as_view(), name="group-finance-budgets"),
    path("budgets/<int:pk>/approve/", BudgetApproveView.as_view(), name="group-finance-budget-approve"),
    path("expenses/", ExpenseListCreateView.as_view(), name="group-finance-expenses"),
    path("expenses/<int:pk>/review/", ExpenseReviewView.as_view(), name="group-finance-expense-review"),
    path("expenses/<int:pk>/settle/", ExpenseSettleView.as_view(), name="group-finance-expense-settle"),
    path("income/", IncomeRecordListCreateView.as_view(), name="group-finance-income"),
    path("income/<int:pk>/review/", IncomeRecordReviewView.as_view(), name="group-finance-income-review"),
    path("assets/", AssetRecordListCreateView.as_view(), name="group-finance-assets"),
    path("asset-events/", AssetEventListCreateView.as_view(), name="group-finance-asset-events"),
    path("asset-events/<int:pk>/review/", AssetEventReviewView.as_view(), name="group-finance-asset-event-review"),
    path("ledger/accounts/", LedgerAccountListCreateView.as_view(), name="group-finance-ledger-accounts"),
    path("ledger/journals/", JournalEntryListCreateView.as_view(), name="group-finance-journals"),
    path("ledger/journals/<int:pk>/post/", JournalEntryPostView.as_view(), name="group-finance-journal-post"),
    path("ledger/trial-balance/", LedgerTrialBalanceView.as_view(), name="group-finance-trial-balance"),
    path("ledger/profit-and-loss/", LedgerProfitAndLossView.as_view(), name="group-finance-profit-and-loss"),
    path("ledger/balance-sheet/", LedgerBalanceSheetView.as_view(), name="group-finance-balance-sheet"),
    path("ledger/periods/", AccountingPeriodListCreateView.as_view(), name="group-finance-accounting-periods"),
    path("ledger/periods/<int:pk>/close/", AccountingPeriodCloseView.as_view(), name="group-finance-accounting-period-close"),
    path("ledger/reconciliation/", LedgerReconciliationView.as_view(), name="group-finance-ledger-reconciliation"),
    path("audit-events/", FinanceAuditEventListView.as_view(), name="group-finance-audit-events"),
]
