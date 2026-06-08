import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';
import { ChangeDetectorRef } from '@angular/core';

@Component({
  selector: 'app-encargados',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './encargados.component.html',
  styleUrls: ['./encargados.component.scss']
})
export class EncargadosComponent implements OnInit {
  nombre = '';
  email = '';
  telefono = '';
  password = '';
  tipoEncargado = 'tecnico'; // 🚀 Por defecto sugerimos Técnico
  encargados: any[] = [];
  esDueno = false;
  loading = true;
  guardando = false;

  private API_URL = environment.apiUrl;

  constructor(private http: HttpClient,private cdr: ChangeDetectorRef) {}

  ngOnInit(): void {
    setTimeout(() => {
    this.cdr.detectChanges();
  }, 0);

  this.verificarPermiso();
  }

  verificarPermiso(): void {
    const userId = localStorage.getItem('user_id');
    const tipoEncargadoLocal = localStorage.getItem('tipo_encargado'); 

    if (!userId) {
      this.loading = false;
      return;
    }

    this.http.get<any>(`${this.API_URL}/taller/perfil/${userId}`).subscribe({
      next: (res) => {
        const esDuenoDirecto = res.es_dueno === true; 
        
        // El formulario se abre tanto para el Dueño como para el Administrador
        this.esDueno = esDuenoDirecto || tipoEncargadoLocal === 'administrador'; 

        localStorage.setItem('taller_id', res.id);

        if (this.esDueno) {
          this.cargarEncargados(res.id);
        } else {
          this.loading = false;
          this.cdr.detectChanges();
        }
      },
      error: () => {
        this.loading = false;
        this.cdr.detectChanges();
      }
    });
  }

  cargarEncargados(tallerId: string): void {
    this.http.get<any[]>(`${this.API_URL}/taller/encargados/${tallerId}`).subscribe({
      next: (res) => {
        this.encargados = res || [];
        this.loading = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.encargados = [];
        this.loading = false;
        this.cdr.detectChanges();
      }
    });
  }

  registrarEncargado(): void {
    const tallerId = localStorage.getItem('taller_id') || '';
    const tipoEncargadoLocal = localStorage.getItem('tipo_encargado');

    if (!this.nombre || !this.email || !this.password) {
      alert('Completa nombre, email y contraseña.');
      return;
    }

    // 🚨 CONTROL VISUAL FRONTEND: Si es administrador e intenta burlar el select
    if (tipoEncargadoLocal === 'administrador' && this.tipoEncargado === 'administrador') {
      alert('Como administrador, solo tienes permitido registrar Técnicos.');
      return;
    }

    this.guardando = true;

    this.http.post(`${this.API_URL}/taller/encargados`, {
      taller_id: tallerId,
      creador_id: localStorage.getItem('user_id'),
      nombre: this.nombre,
      email: this.email,
      telefono: this.telefono,
      password: this.password,
      tipo_encargado: this.tipoEncargado
    }).subscribe({
      next: () => {
        alert('Personal registrado correctamente');
        this.nombre = '';
        this.email = '';
        this.telefono = '';
        this.password = '';
        this.tipoEncargado = 'tecnico'; 
        this.guardando = false;
        this.cdr.detectChanges();
        this.cargarEncargados(tallerId!);
      },
      error: (err) => {
        console.error(err);
        alert(err.error?.detail || 'Error al registrar encargado');
        this.guardando = false;
        this.cdr.detectChanges();
      }
    });
  }
}