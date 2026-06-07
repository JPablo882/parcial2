import { Routes } from '@angular/router';

import { LoginComponent } from './pages/login/login.component';
import { RegistroTallerComponent } from './pages/registro-taller/registro-taller.component';
import { TallerDashboardComponent } from './components/taller-dashboard/taller-dashboard.component';
import { TallerServiciosComponent } from './pages/taller-servicios/taller-servicios.component';
import { SaldoComponent } from './pages/saldo/saldo.component';
import { PerfilTallerComponent } from './pages/perfil-taller/perfil-taller.component';
import { MapaTecnicoComponent } from './pages/mapa-tecnico/mapa-tecnico.component';

export const routes: Routes = [
  { path: '', component: LoginComponent },
  { path: 'registro-taller', component: RegistroTallerComponent },
  { path: 'dashboard', component: TallerDashboardComponent },
  { path: 'servicios', component: TallerServiciosComponent },
  { path: 'perfil-taller', component: PerfilTallerComponent },
  { path: 'saldo', component: SaldoComponent },
  {
  path: 'pasarela-pago',
  loadComponent: () =>
    import('./pages/pasarela-pago/pasarela-pago')
      .then(m => m.PasarelaPago)
},

  {
    path: 'encargados',
    loadComponent: () =>
      import('./pages/encargados/encargados.component')
        .then(m => m.EncargadosComponent)
  },

  {
    path: 'solicitudes-atendiendo',
    loadComponent: () =>
      import('./pages/solicitudes-atendiendo/solicitudes-atendiendo.component')
        .then(m => m.SolicitudesAtendiendoComponent)
  },

  {
    path: 'cotizacion/:id',
    loadComponent: () =>
      import('./pages/cotizacion/cotizacion')
        .then(m => m.Cotizacion)
  },
  {
  path: 'mapa-tecnico',
  component: MapaTecnicoComponent // 👈 Cambiamos el loadComponent perezoso por carga directa
  },
  {
  path: 'frecuencia-accidentes',
  loadComponent: () =>
    import('./pages/frecuencia-accidentes/frecuencia-accidentes')
      .then(m => m.FrecuenciaAccidentes)
},
{
  path: 'asistente-ia',
  loadComponent: () =>
    import('./pages/asistente-ia/asistente-ia')
      .then(m => m.AsistenteIa)
},
{
  path: 'reportes',
  loadComponent: () =>
    import('./pages/reportes/reportes')
      .then(m => m.Reportes)
},
{
  path: 'kpi-negocio',
  loadComponent: () =>
    import('./pages/kpi-negocio/kpi-negocio')
      .then(m => m.KpiNegocio)
},
// En app.routes.ts añade esto dentro de las rutas hijas o principales:
{
  path: 'mapa-tecnico',
  loadComponent: () => import('./pages/mapa-tecnico/mapa-tecnico.component').then(m => m.MapaTecnicoComponent)
}

];