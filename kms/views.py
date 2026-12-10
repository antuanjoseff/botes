from django.shortcuts import render
from django.views.generic import TemplateView

class MapView(TemplateView):
    """Renderiza la aplicación Vue.js del mapa de rutas."""
    template_name = 'kms/map.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['debug'] = __import__('django').conf.settings.DEBUG
        return context
