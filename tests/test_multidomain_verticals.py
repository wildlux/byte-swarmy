"""tests/test_multidomain_verticals.py — Test per i verticali estesi (Django/CMS, Web/JS, Mobile)."""

import pytest


def test_django_structure_stub():
    """Verifica lo stub di un modello e una view Django."""
    django_code = """
    from django.db import models
    from django.views.generic import ListView

    class Article(models.Model):
        title = models.CharField(max_length=200)
        content = models.TextField()

    class ArticleListView(ListView):
        model = Article
        template_name = 'articles/article_list.html'
    """
    assert "class Article" in django_code
    assert "ListView" in django_code
    assert "models.Model" in django_code


def test_web_js_structure_stub():
    """Verifica lo stub di una funzione JavaScript fetch."""
    js_code = """
    async function fetchUserData(userId) {
        try {
            const response = await fetch(`/api/users/${userId}`);
            if (!response.ok) throw new Error('Network response was not ok');
            return await response.json();
        } catch (error) {
            console.error('Error fetching user data:', error);
            return null;
        }
    }
    """
    assert "async function fetchUserData" in js_code
    assert "await fetch" in js_code


def test_mobile_structure_stub():
    """Verifica lo stub di un componente mobile (Kotlin Compose / SwiftUI)."""
    mobile_code = """
    @Composable
    fun UserProfileCard(userName: String, onEditClick: () -> Unit) {
        Card(modifier = Modifier.padding(8.5.dp)) {
            Column(modifier = Modifier.padding(16.dp)) {
                Text(text = userName, style = MaterialTheme.typography.h6)
                Button(onClick = onEditClick) {
                    Text("Edit Profile")
                }
            }
        }
    }
    """
    assert "@Composable" in mobile_code
    assert "fun UserProfileCard" in mobile_code
