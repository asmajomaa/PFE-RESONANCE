import React from 'react';
import { Routes, Route } from 'react-router-dom';
import ResoclassesList from './resoclasses/ResoclassesList';
import ResoclassDetail from './resoclasses/ResoclassDetail';
import CombinedMap from './resoclasses/CombinedMap';
import ResoclassNeuralMap from './resoclasses/ResoclassNeuralMap';

export default function ResoclassesPage() {
  return (
    <Routes>
      <Route path="/" element={<ResoclassesList />} />
      <Route path="/combined-map" element={<CombinedMap />} />
      <Route path="/:id" element={<ResoclassDetail />} />
      <Route path="/:id/neural-map" element={<ResoclassNeuralMap />} />
    </Routes>
  );
}
