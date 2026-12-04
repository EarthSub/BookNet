from django.urls import path

from reviews import views

app_name = 'reviews'

urlpatterns = [
    path('', views.ReviewListView.as_view(), name='review-list'),
    path('mine/', views.MyReviewListView.as_view(), name='my-reviews'),
    path('book/<int:book_pk>/', views.BookReviewListView.as_view(), name='book-reviews'),
    path('book/<int:book_pk>/write/', views.ReviewCreateView.as_view(), name='review-create'),
    path('<int:pk>/edit/', views.ReviewUpdateView.as_view(), name='review-update'),
    path('<int:pk>/delete/', views.ReviewDeleteView.as_view(), name='review-delete'),
]
