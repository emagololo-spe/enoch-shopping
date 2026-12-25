from django.urls import path

from .views import (
    DivisionListView, ExpenseCategoryListView, BudgetListCreateView,
    BudgetApproveView, ExpenseListCreateView, ExpenseReviewView,
    ExpenseSettleView, FinanceAuditEventListView, GroupFinanceDashboardView,\n    IncomeRecordListCreateView, IncomeRecordReviewView,
)

urlpatterns = [
    path("dashboard/", GroupFinanceDashboardView.as_view(), name="group-finance-dashboard"),
    path("divisions/", DivisionListView.as_view(), name="group-finance-divisions"),
    path("categories/", ExpenseCategoryListView.as_view(), name="group-finance-categories"),
    path("budgets/", BudgetListCreateView.as_view(), name="group-finance-budgets"),
    path("budgets/<int:pk>/approve/", BudgetApproveView.as_view(), name="group-finance-budget-approve"),
    path("expenses/", ExpenseListCreateView.as_view(), name="group-finance-expenses"),
    path("expenses/<int:pk>/review/", ExpenseReviewView.as_view(), name="group-finance-expense-review"),
    path("expenses/<int:pk>/settle/", ExpenseSettleView.as_view(), name="group-finance-expense-settle"),
    path("income/", IncomeRecordListCreateView.as_view(), name="group-finance-income"),\n    path("income/<int:pk>/review/", IncomeRecordReviewView.as_view(), name="group-finance-income-review"),\n    path("audit-events/", FinanceAuditEventListView.as_view(), name="group-finance-audit-events"),
]
