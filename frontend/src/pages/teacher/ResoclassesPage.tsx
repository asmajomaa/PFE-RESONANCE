import React from 'react';
import { Routes, Route } from 'react-router-dom';
import ResoclassesList from './resoclasses/ResoclassesList';
import ResoclassDetail from './ResoclassDetail';

export default function ResoclassesPage() {
  return (
    <Routes>
      <Route path="/" element={<ResoclassesList />} />
      <Route path="/:id" element={<ResoclassDetail />} />
    </Routes>
  );
}
